from flask import Blueprint, jsonify, request, session
from app.services import user_service
from app.repositories import user_repository
from app.utils import admin_required, api_login_required

users_bp = Blueprint('users', __name__, url_prefix='/api/users')

VALID_SETTINGS = {
    'loan_period_days': int,
    'fine_per_day': float,
    'max_books_per_member': int,
    'damage_fine_fair': float,
    'damage_fine_poor': float,
    'max_renewals': int,
    'overdue_suspend_days': int,
    'reservation_hold_days': int,
}


# ── User Management (admin only) ─────────────────────────────────

@users_bp.route('')
@admin_required
def list_users():
    users = user_service.get_all_users()
    return jsonify([dict(u) for u in users])


@users_bp.route('', methods=['POST'])
@admin_required
def create_user():
    data = request.get_json() or {}
    try:
        user_service.create_user(data)
        user_repository.log_action(
            session['user_id'], 'CREATE_USER', 'user', None,
            f"Created user: {data.get('username')}"
        )
        return jsonify({'message': 'User created'}), 201
    except ValueError as e:
        return jsonify({'error': str(e)}), 400


@users_bp.route('/<int:user_id>', methods=['GET'])
@admin_required
def get_user(user_id):
    user = user_service.get_user(user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    return jsonify(dict(user))


@users_bp.route('/<int:user_id>', methods=['PUT'])
@admin_required
def update_user(user_id):
    data = request.get_json() or {}
    try:
        user_service.update_user(user_id, data)
        user_repository.log_action(session['user_id'], 'UPDATE_USER', 'user', user_id)
        return jsonify({'message': 'User updated'})
    except ValueError as e:
        return jsonify({'error': str(e)}), 400


@users_bp.route('/<int:user_id>/deactivate', methods=['POST'])
@admin_required
def deactivate_user(user_id):
    try:
        user_service.deactivate_user(user_id, session['user_id'])
        user_repository.log_action(session['user_id'], 'DEACTIVATE_USER', 'user', user_id)
        return jsonify({'message': 'User deactivated'})
    except ValueError as e:
        return jsonify({'error': str(e)}), 400


@users_bp.route('/<int:user_id>/reactivate', methods=['POST'])
@admin_required
def reactivate_user(user_id):
    try:
        user_service.reactivate_user(user_id)
        user_repository.log_action(session['user_id'], 'REACTIVATE_USER', 'user', user_id)
        return jsonify({'message': 'User reactivated'})
    except ValueError as e:
        return jsonify({'error': str(e)}), 400


@users_bp.route('/<int:user_id>/reset-password', methods=['POST'])
@admin_required
def reset_password(user_id):
    data = request.get_json() or {}
    try:
        user_service.reset_password(user_id, data)
        user_repository.log_action(session['user_id'], 'RESET_PASSWORD', 'user', user_id)
        return jsonify({'message': 'Password reset successfully'})
    except ValueError as e:
        return jsonify({'error': str(e)}), 400


# ── Library Settings (admin only) ────────────────────────────────

@users_bp.route('/settings', methods=['GET'])
@api_login_required
def get_settings():
    settings = user_repository.get_all_settings()
    return jsonify({row['key']: row['value'] for row in settings})


@users_bp.route('/settings', methods=['PUT'])
@admin_required
def update_settings():
    data = request.get_json() or {}
    errors = {}
    for key, value in data.items():
        if key not in VALID_SETTINGS:
            errors[key] = f"Unknown setting '{key}'"
            continue
        try:
            cast = VALID_SETTINGS[key]
            cast_value = cast(value)
            if cast_value <= 0:
                raise ValueError("must be positive")
            user_repository.upsert_setting(key, str(cast_value))
        except (ValueError, TypeError):
            errors[key] = f"Invalid value for '{key}'"

    if errors:
        return jsonify({'error': 'Some settings could not be updated', 'details': errors}), 400

    user_repository.log_action(session['user_id'], 'UPDATE_SETTINGS', details=str(data))
    return jsonify({'message': 'Settings updated'})


# ── Audit Log (admin only) ───────────────────────────────────────

@users_bp.route('/audit-log')
@admin_required
def get_audit_log():
    from app.database import get_db
    db = get_db()
    page = max(1, int(request.args.get('page', 1)))
    limit = min(100, max(1, int(request.args.get('limit', 50))))
    offset = (page - 1) * limit

    logs = db.execute('''
        SELECT al.id, al.action, al.entity_type, al.entity_id,
               al.details, al.timestamp,
               u.username, u.full_name
        FROM audit_log al
        LEFT JOIN users u ON al.user_id = u.id
        ORDER BY al.timestamp DESC
        LIMIT ? OFFSET ?
    ''', (limit, offset)).fetchall()

    total = db.execute('SELECT COUNT(*) as count FROM audit_log').fetchone()['count']
    return jsonify({
        'data': [dict(l) for l in logs],
        'page': page,
        'limit': limit,
        'total': total
    })
