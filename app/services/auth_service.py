from werkzeug.security import check_password_hash
from app.repositories import auth_repository

def login(username, password):
    user = auth_repository.get_user_by_username(username)
    
    if not user:
        raise ValueError("Invalid username or password")
    
    if not check_password_hash(user['password_hash'], password):
        raise ValueError("Invalid username or password")
    
    # Return safe user data — never return password hash
    return {
        'id': user['id'],
        'username': user['username'],
        'role': user['role'],
        'full_name': user['full_name']
    }