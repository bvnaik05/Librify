from functools import wraps
from flask import session, jsonify


def api_login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'Authentication required'}), 401
        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'Authentication required'}), 401
        if session.get('role') != 'admin':
            return jsonify({'error': 'Admin access required'}), 403
        return f(*args, **kwargs)
    return decorated_function


def require_fields(data, *fields):
    """Return error response tuple if any field is missing/empty, else None."""
    missing = [f for f in fields if not data.get(f)]
    if missing:
        return jsonify({'error': f"Missing required fields: {', '.join(missing)}"}), 400
    return None


def validate_enum(value, allowed, field_name):
    """Return error response tuple if value is not in allowed set, else None."""
    if value not in allowed:
        return jsonify({'error': f"Invalid {field_name}. Must be one of: {', '.join(allowed)}"}), 400
    return None
