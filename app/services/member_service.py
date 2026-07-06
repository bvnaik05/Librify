from app.repositories import member_repository
from app.database import get_db
import uuid
from datetime import date, timedelta

def get_all_members():
    return member_repository.get_all_members()

def get_member(member_id):
    return member_repository.get_member_by_id(member_id)

def add_member(data):
    # Validate required fields
    if not data.get('first_name') or not data.get('last_name'):
        raise ValueError("First and last name are required")
    if not data.get('phone'):
        raise ValueError("Phone number is required")

    # Normalise email: store NULL rather than '' so the UNIQUE
    # constraint doesn't collide across members without an email.
    email = (data.get('email') or '').strip() or None
    if email:
        existing = get_db().execute(
            'SELECT id FROM members WHERE email = ?', (email,)
        ).fetchone()
        if existing:
            raise ValueError(f"A member with the email '{email}' already exists")

    # Auto-generate member code — LIB + 6 random characters
    member_code = 'LIB' + uuid.uuid4().hex[:6].upper()

    # Membership is valid for 1 year from today
    start = date.today()
    expiry = start + timedelta(days=365)

    member_repository.add_member(
        member_code=member_code,
        first_name=data['first_name'].strip(),
        last_name=data['last_name'].strip(),
        email=email,
        phone=data['phone'].strip(),
        membership_start=start.isoformat(),
        membership_expiry=expiry.isoformat()
    )
    return member_code


def get_member_history(member_id):
    return member_repository.get_member_history(member_id)


# ── Reading preferences (onboarding) ────────────────────────────────────────
# Favourite genres/authors captured once after activation. They seed the
# recommendation engine before the member has any borrowing history.

def get_preferences(member_id):
    db = get_db()
    cats = db.execute(
        "SELECT category_id FROM member_preferences "
        "WHERE member_id = ? AND pref_type = 'category' AND category_id IS NOT NULL",
        (member_id,)
    ).fetchall()
    authors = db.execute(
        "SELECT author FROM member_preferences "
        "WHERE member_id = ? AND pref_type = 'author' AND author IS NOT NULL",
        (member_id,)
    ).fetchall()
    return {
        'category_ids': [r['category_id'] for r in cats],
        'authors': [r['author'] for r in authors],
    }


def save_preferences(member_id, category_ids=None, authors=None):
    """Replace a member's preferences and mark them onboarded. Idempotent — safe
    to call again if they revisit the step."""
    db = get_db()
    category_ids = category_ids or []
    authors = [a.strip() for a in (authors or []) if a and a.strip()]

    db.execute('DELETE FROM member_preferences WHERE member_id = ?', (member_id,))
    for cid in category_ids:
        try:
            cid = int(cid)
        except (TypeError, ValueError):
            continue
        db.execute(
            "INSERT OR IGNORE INTO member_preferences (member_id, pref_type, category_id) "
            "VALUES (?, 'category', ?)",
            (member_id, cid)
        )
    for author in authors:
        db.execute(
            "INSERT OR IGNORE INTO member_preferences (member_id, pref_type, author) "
            "VALUES (?, 'author', ?)",
            (member_id, author)
        )
    db.execute('UPDATE members SET onboarded_prefs = 1 WHERE id = ?', (member_id,))
    db.commit()
    return get_preferences(member_id)


# Reservations are handled by app/services/reservation_service.py.