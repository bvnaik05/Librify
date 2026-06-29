from flask import jsonify


def api_login_required(f):
    # Auth bypassed — dummy landing page active
    return f


def admin_required(f):
    # Auth bypassed — dummy landing page active
    return f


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
