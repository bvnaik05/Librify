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

# Reservations are handled by app/services/reservation_service.py.