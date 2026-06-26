from werkzeug.security import generate_password_hash
from app.repositories import user_repository

ALLOWED_ROLES = {'admin', 'staff'}


def get_all_users():
    return user_repository.get_all_users()


def get_user(user_id):
    return user_repository.get_user_by_id(user_id)


def create_user(data):
    username = (data.get('username') or '').strip()
    password = (data.get('password') or '').strip()
    role = data.get('role', 'staff')
    full_name = (data.get('full_name') or '').strip()

    if not username or not password or not full_name:
        raise ValueError("username, password, and full_name are required")
    if role not in ALLOWED_ROLES:
        raise ValueError(f"role must be one of: {', '.join(ALLOWED_ROLES)}")
    if len(password) < 6:
        raise ValueError("Password must be at least 6 characters")
    if user_repository.get_user_by_username(username):
        raise ValueError(f"Username '{username}' already exists")

    password_hash = generate_password_hash(password)
    user_repository.create_user(username, password_hash, role, full_name)


def update_user(user_id, data):
    user = user_repository.get_user_by_id(user_id)
    if not user:
        raise ValueError("User not found")

    full_name = (data.get('full_name') or '').strip() or user['full_name']
    role = data.get('role', user['role'])
    if role not in ALLOWED_ROLES:
        raise ValueError(f"role must be one of: {', '.join(ALLOWED_ROLES)}")

    user_repository.update_user(user_id, full_name, role)


def deactivate_user(user_id, requesting_user_id):
    if user_id == requesting_user_id:
        raise ValueError("Cannot deactivate your own account")
    user = user_repository.get_user_by_id(user_id)
    if not user:
        raise ValueError("User not found")
    user_repository.set_active(user_id, 0)


def reactivate_user(user_id):
    user = user_repository.get_user_by_id(user_id)
    if not user:
        raise ValueError("User not found")
    user_repository.set_active(user_id, 1)


def reset_password(user_id, data):
    user = user_repository.get_user_by_id(user_id)
    if not user:
        raise ValueError("User not found")
    new_password = (data.get('new_password') or '').strip()
    if len(new_password) < 6:
        raise ValueError("Password must be at least 6 characters")
    user_repository.update_password(user_id, generate_password_hash(new_password))
