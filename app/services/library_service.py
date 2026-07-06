"""
Library onboarding — first-run setup for a single library per install.

The landing page targets librarians: the first thing a new library does is run
the setup wizard, which creates the library's identity, the first admin
account, and a join_code. Members then register with that code and wait for
admin approval. Once the `library` row exists the app is "configured" and the
wizard steps aside.
"""
import re
import secrets

from werkzeug.security import generate_password_hash

from app.database import get_db
from app.repositories import user_repository

# Unambiguous alphabet (no 0/O, 1/I) so a code is easy to read out and type.
_CODE_ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'
_EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


class SetupError(ValueError):
    """Validation/state failure during setup, carrying an HTTP status."""
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def get_library():
    db = get_db()
    return db.execute('SELECT * FROM library ORDER BY id LIMIT 1').fetchone()


def is_configured():
    """True once the library has been set up (a library row exists)."""
    return get_library() is not None


def _new_join_code(db):
    for _ in range(30):
        code = ''.join(secrets.choice(_CODE_ALPHABET) for _ in range(6))
        if not db.execute('SELECT 1 FROM library WHERE join_code = ?', (code,)).fetchone():
            return code
    raise SetupError('Could not allocate a join code, please retry', 500)


def setup(details):
    """Create the library and its first admin account. Returns the admin user
    row (dict) plus the freshly-minted join code. Refuses to run twice."""
    if is_configured():
        raise SetupError('This library is already set up', 409)

    lib_name = (details.get('library_name') or '').strip()
    admin_name = (details.get('admin_name') or '').strip()
    username = (details.get('username') or '').strip()
    password = details.get('password') or ''
    contact_email = (details.get('contact_email') or '').strip().lower()

    if not lib_name:
        raise SetupError('Please give your library a name')
    if not admin_name:
        raise SetupError('Please enter the administrator name')
    if not username:
        raise SetupError('Please choose an admin username')
    if len(password) < 8:
        raise SetupError('Admin password must be at least 8 characters')
    if contact_email and not _EMAIL_RE.match(contact_email):
        raise SetupError('Please enter a valid contact email')
    if user_repository.get_user_by_username(username):
        raise SetupError('That username is taken, choose another', 409)

    db = get_db()
    join_code = _new_join_code(db)
    cur = db.execute(
        '''INSERT INTO library (name, join_code, address, city, contact_email, contact_phone)
           VALUES (?, ?, ?, ?, ?, ?)''',
        (lib_name, join_code,
         (details.get('address') or '').strip() or None,
         (details.get('city') or '').strip() or None,
         contact_email or None,
         (details.get('contact_phone') or '').strip() or None)
    )
    library_id = cur.lastrowid

    admin_cur = db.execute(
        'INSERT INTO users (username, password_hash, role, full_name) VALUES (?, ?, ?, ?)',
        (username, generate_password_hash(password), 'admin', admin_name)
    )
    admin_id = admin_cur.lastrowid
    user_repository.log_action(admin_id, 'LIBRARY_SETUP', 'library', library_id,
                               f'{lib_name} configured; join code {join_code}')
    db.commit()

    admin = db.execute('SELECT id, username, role, full_name FROM users WHERE id = ?',
                       (admin_id,)).fetchone()
    return {'admin': dict(admin), 'join_code': join_code, 'library_name': lib_name}


def validate_join_code(code):
    """True if `code` matches this library's join code (case-insensitive)."""
    lib = get_library()
    if not lib:
        return False
    return (code or '').strip().upper() == lib['join_code'].upper()


# ── Paid-membership config ──────────────────────────────────────────────────
# Fee and period are stored in library_settings (admin-editable); the QR image
# lives on the single `library` row as a base64 data-URI.

def get_membership_fee():
    val = user_repository.get_setting('membership_fee')
    try:
        return float(val)
    except (TypeError, ValueError):
        return 500.0


def get_membership_period_days():
    val = user_repository.get_setting('membership_period_days')
    try:
        return int(val)
    except (TypeError, ValueError):
        return 30


def get_payment_config():
    """Everything a member needs on the payment screen (and the admin settings
    prefill): the fee, period, and the uploaded QR data-URI (may be None)."""
    lib = get_library()
    return {
        'fee': get_membership_fee(),
        'period_days': get_membership_period_days(),
        'payment_qr': lib['payment_qr'] if lib and 'payment_qr' in lib.keys() else None,
    }


# Guard the in-DB QR image: base64 data-URIs balloon fast, so cap the stored
# size and only accept the image types a phone gallery/screenshot produces.
_MAX_QR_BYTES = 1_500_000  # ~1.5 MB of raw image → ~2 MB base64
_ALLOWED_QR_MIME = ('image/png', 'image/jpeg', 'image/webp')


def update_payment_settings(qr_data_uri=None, fee=None, period_days=None):
    """Store the payment QR (base64 data-URI) and/or fee/period. Each argument is
    optional so the same call powers both first-run onboarding and later edits.
    Raises SetupError on a bad image or non-positive amounts."""
    db = get_db()
    lib = get_library()
    if not lib:
        raise SetupError('Library is not set up yet', 409)

    if qr_data_uri is not None:
        header, _, _ = qr_data_uri.partition(',')
        mime = header.split(';')[0].removeprefix('data:').strip().lower()
        if not header.startswith('data:') or mime not in _ALLOWED_QR_MIME:
            raise SetupError('Please upload a PNG, JPG or WebP image of your QR')
        if len(qr_data_uri) > _MAX_QR_BYTES * 2:
            raise SetupError('That image is too large — please upload one under 1.5 MB')
        db.execute('UPDATE library SET payment_qr = ? WHERE id = ?', (qr_data_uri, lib['id']))

    if fee is not None:
        try:
            fee = float(fee)
        except (TypeError, ValueError):
            raise SetupError('Membership fee must be a number')
        if fee <= 0:
            raise SetupError('Membership fee must be greater than zero')
        user_repository.upsert_setting('membership_fee', str(fee))

    if period_days is not None:
        try:
            period_days = int(period_days)
        except (TypeError, ValueError):
            raise SetupError('Membership period must be a whole number of days')
        if period_days <= 0:
            raise SetupError('Membership period must be greater than zero')
        user_repository.upsert_setting('membership_period_days', str(period_days))

    db.commit()
    return get_payment_config()
