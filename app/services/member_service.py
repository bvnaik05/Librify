from app.repositories import member_repository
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

    # Auto-generate member code — LIB + 6 random characters
    member_code = 'LIB' + uuid.uuid4().hex[:6].upper()

    # Membership is valid for 1 year from today
    start = date.today()
    expiry = start + timedelta(days=365)

    member_repository.add_member(
        member_code=member_code,
        first_name=data['first_name'],
        last_name=data['last_name'],
        email=data.get('email'),
        phone=data['phone'],
        membership_start=start.isoformat(),
        membership_expiry=expiry.isoformat()
    )
    return member_code


def get_member_history(member_id):
    return member_repository.get_member_history(member_id)

def join_waitlist(book_id, member_id):
    member_repository.add_to_waitlist(book_id, member_id)

def get_waitlist_for_book(book_id):
    return member_repository.get_waitlist_for_book(book_id)

def get_member_waitlist(member_id):
    return member_repository.get_member_waitlist(member_id)