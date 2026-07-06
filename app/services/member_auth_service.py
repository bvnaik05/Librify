"""Member portal authentication: email/password signup + login, Google
Sign-In, and the legacy member-code/phone flow.

All three paths resolve to a row in `members`, so a self-service signup is a
first-class library member end to end — it can borrow, reserve, and rent
exactly like a staff-created member.
"""
import json
import re
import ssl
import urllib.parse
import urllib.request
import uuid
from datetime import date, timedelta

from flask import current_app
from werkzeug.security import check_password_hash, generate_password_hash

from app.database import get_db
from app.repositories import user_repository

_EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def clean_phone(raw):
    """Normalise and validate a phone number for storage.

    Strips spaces, dashes, brackets and a leading '+', then requires 10–15
    digits (10 for a bare Indian mobile, more once a country code is included).
    Returns the digit string, or raises AuthError so no member is ever stored
    with a blank / junk phone. Shared by every path that creates a member so the
    rule is enforced in exactly one place.
    """
    digits = re.sub(r'[\s\-().]', '', (raw or '').strip())
    if digits.startswith('+'):
        digits = digits[1:]
    if not digits:
        raise AuthError('Please enter your phone number')
    if not digits.isdigit():
        raise AuthError('Phone number may only contain digits')
    if not (10 <= len(digits) <= 15):
        raise AuthError('Please enter a valid phone number (10–15 digits)')
    return digits

# New self-service signups get a one-year membership, mirroring what the
# admin panel grants when staff register a member manually.
_MEMBERSHIP_DAYS = 365


class AuthError(ValueError):
    """Auth failure with an HTTP status the route can pass through."""
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _new_member_code(db):
    # Same shape the seeders use (LIB + 6 uppercase hex), retried on the
    # off-chance of a collision since member_code is UNIQUE.
    for _ in range(20):
        code = 'LIB' + uuid.uuid4().hex[:6].upper()
        if not db.execute('SELECT 1 FROM members WHERE member_code = ?', (code,)).fetchone():
            return code
    raise AuthError('Could not allocate a member code, please retry', 500)


def _split_name(full_name):
    parts = full_name.strip().split()
    if not parts:
        return 'Member', ''
    return parts[0], ' '.join(parts[1:])


def _public(member):
    from app.services import membership_service
    return {
        'id': member['id'],
        'member_code': member['member_code'],
        'name': f"{member['first_name']} {member['last_name']}".strip(),
        'avatar_url': member['avatar_url'],
        # Drives portal routing: 'awaiting_payment' → payment screen,
        # 'awaiting_verification' → waiting screen, 'active' → the portal.
        'membership_state': membership_service.membership_state(member),
    }


def _ensure_not_suspended(member):
    if member['status'] == 'Suspended':
        raise AuthError('Your account is suspended. Contact the library.', 403)


def _ensure_approved(member):
    """A declined join request can never sign in. Pending members CAN sign in —
    they land on the payment screen and stay gated out of the portal proper by
    `membership_active_required` until their payment is verified."""
    status = member['approval_status'] if 'approval_status' in member.keys() else 'Approved'
    if status == 'Rejected':
        raise AuthError('Your join request was declined. Please contact the library.', 403)


def _record_login(db, member_id):
    db.execute("UPDATE members SET last_login = datetime('now') WHERE id = ?", (member_id,))
    db.commit()


def signup(full_name, email, password, join_code, phone=None):
    from app.services import library_service
    full_name = (full_name or '').strip()
    email = (email or '').strip().lower()
    password = password or ''

    if not full_name:
        raise AuthError('Please tell us your name')
    if not _EMAIL_RE.match(email):
        raise AuthError('Please enter a valid email address')
    # Phone is mandatory so a self-service member is stored with the same
    # complete details as one a librarian registers at the desk.
    phone = clean_phone(phone)
    if len(password) < 8:
        raise AuthError('Password must be at least 8 characters')
    if not library_service.is_configured():
        raise AuthError('This library is not set up yet. Please check back soon.', 400)
    if not library_service.validate_join_code(join_code):
        raise AuthError('That library code is not valid. Ask your librarian for the code.', 403)

    db = get_db()
    existing = db.execute('SELECT id, password_hash FROM members WHERE lower(email) = ?', (email,)).fetchone()
    if existing:
        raise AuthError('An account with this email already exists — sign in instead', 409)

    first, last = _split_name(full_name)
    code = _new_member_code(db)
    today = date.today()
    # Registered but Pending — the member cannot sign in until a librarian
    # approves them from the dashboard queue.
    cur = db.execute(
        '''INSERT INTO members (member_code, first_name, last_name, email, phone,
                                membership_start, membership_expiry, status,
                                password_hash, approval_status, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, 'Active', ?, 'Pending', datetime('now'))''',
        (code, first, last, email, phone, today.isoformat(),
         (today + timedelta(days=_MEMBERSHIP_DAYS)).isoformat(),
         generate_password_hash(password))
    )
    member_id = cur.lastrowid
    user_repository.log_action(None, 'MEMBER_SIGNUP', 'member', member_id, f'{email} via password (pending payment)')
    db.commit()

    # Signed up but not yet paid: they get a session and land on the payment
    # screen (membership_state = 'awaiting_payment').
    member = db.execute('SELECT * FROM members WHERE id = ?', (member_id,)).fetchone()
    return _public(member)


def login(email, password):
    email = (email or '').strip().lower()
    db = get_db()
    member = db.execute('SELECT * FROM members WHERE lower(email) = ?', (email,)).fetchone()
    if not member or not member['password_hash'] or not check_password_hash(member['password_hash'], password or ''):
        raise AuthError('Invalid email or password', 401)
    _ensure_approved(member)
    _ensure_not_suspended(member)
    _record_login(db, member['id'])
    return _public(member)


def login_with_member_code(member_code, phone):
    """Legacy flow kept for members registered at the desk without an email."""
    member_code = (member_code or '').strip().upper()
    phone = (phone or '').strip()
    if not member_code or not phone:
        raise AuthError('Member code and phone are required')
    db = get_db()
    member = db.execute(
        'SELECT * FROM members WHERE member_code = ? AND phone = ?',
        (member_code, phone)
    ).fetchone()
    if not member:
        raise AuthError('Invalid member code or phone number', 401)
    _ensure_approved(member)
    _ensure_not_suspended(member)
    _record_login(db, member['id'])
    return _public(member)


def _verify_google_token(credential):
    """Validate a Google ID token and return its claims.

    Uses Google's tokeninfo endpoint (which checks the signature server-side)
    instead of pulling in a JWT dependency; we still verify audience, issuer
    and that the email is verified.
    """
    client_id = current_app.config.get('GOOGLE_CLIENT_ID')
    if not client_id:
        raise AuthError('Google Sign-In is not configured on this server', 501)

    url = 'https://oauth2.googleapis.com/tokeninfo?id_token=' + urllib.parse.quote(credential)
    try:
        with urllib.request.urlopen(url, timeout=8, context=ssl.create_default_context()) as r:
            claims = json.loads(r.read())
    except Exception:
        raise AuthError('Could not verify Google sign-in, please try again', 401)

    if claims.get('aud') != client_id:
        raise AuthError('Google token was issued for a different app', 401)
    if claims.get('iss') not in ('accounts.google.com', 'https://accounts.google.com'):
        raise AuthError('Google token has an invalid issuer', 401)
    if claims.get('email_verified') not in ('true', True):
        raise AuthError('Your Google email address is not verified', 401)
    return claims


def login_with_google(credential, join_code=None, phone=None):
    from app.services import library_service
    if not credential:
        raise AuthError('Missing Google credential')
    claims = _verify_google_token(credential)
    sub = claims['sub']
    email = (claims.get('email') or '').lower()
    picture = claims.get('picture')

    db = get_db()
    member = db.execute('SELECT * FROM members WHERE google_sub = ?', (sub,)).fetchone()

    if not member and email:
        # First Google sign-in for an existing email account — link the two so
        # either method reaches the same membership from now on.
        member = db.execute('SELECT * FROM members WHERE lower(email) = ?', (email,)).fetchone()
        if member:
            db.execute(
                'UPDATE members SET google_sub = ?, avatar_url = COALESCE(avatar_url, ?) WHERE id = ?',
                (sub, picture, member['id'])
            )

    if not member:
        # Brand-new member joining via Google — same gate as a form signup: a
        # valid library code, then Pending until a librarian approves.
        if not library_service.is_configured():
            raise AuthError('This library is not set up yet. Please check back soon.', 400)
        if not library_service.validate_join_code(join_code):
            raise AuthError('To join with Google, enter your library code first.', 403)
        # A new Google member also supplies a phone (from the join form) so the
        # record is complete — exactly like the email/password path.
        phone = clean_phone(phone)
        first = claims.get('given_name') or (claims.get('name') or email or 'Member').split()[0]
        last = claims.get('family_name') or ''
        code = _new_member_code(db)
        today = date.today()
        cur = db.execute(
            '''INSERT INTO members (member_code, first_name, last_name, email, phone,
                                    membership_start, membership_expiry, status,
                                    google_sub, avatar_url, approval_status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'Active', ?, ?, 'Pending', datetime('now'))''',
            (code, first, last, email or None, phone, today.isoformat(),
             (today + timedelta(days=_MEMBERSHIP_DAYS)).isoformat(), sub, picture)
        )
        user_repository.log_action(None, 'MEMBER_SIGNUP', 'member', cur.lastrowid, f'{email} via Google (pending payment)')
        db.commit()
        member = db.execute('SELECT * FROM members WHERE id = ?', (cur.lastrowid,)).fetchone()
        return _public(member)

    _ensure_approved(member)
    _ensure_not_suspended(member)
    _record_login(db, member['id'])
    return _public(member)
