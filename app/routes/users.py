import re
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

    # Admin log: only staff-performed actions (user_id set). Automated system
    # events and member self-signups have no staff actor and are excluded.
    logs = db.execute('''
        SELECT al.id, al.action, al.entity_type, al.entity_id,
               al.details, al.timestamp,
               u.username, u.full_name
        FROM audit_log al
        JOIN users u ON al.user_id = u.id
        ORDER BY al.timestamp DESC
        LIMIT ? OFFSET ?
    ''', (limit, offset)).fetchall()

    total = db.execute(
        'SELECT COUNT(*) as count FROM audit_log WHERE user_id IS NOT NULL'
    ).fetchone()['count']
    data = [_enrich_audit_row(db, dict(l)) for l in logs]
    return jsonify({
        'data': data,
        'page': page,
        'limit': limit,
        'total': total
    })


# ── Audit enrichment ─────────────────────────────────────────────
# Raw audit rows only store an entity_type + entity_id and a terse details
# string. Resolve those references into human-readable member/book labels so
# the log reads as a clear "who did what to whom" record.

def _member_label(db, member_id):
    if not member_id:
        return None
    m = db.execute(
        'SELECT first_name, last_name, member_code FROM members WHERE id = ?',
        (member_id,)
    ).fetchone()
    return f"{m['first_name']} {m['last_name']} ({m['member_code']})" if m else None


def _book_title(db, book_id):
    if not book_id:
        return None
    b = db.execute('SELECT title FROM books WHERE id = ?', (book_id,)).fetchone()
    return b['title'] if b else None


def _book_title_from_copy(db, copy_id):
    row = db.execute(
        'SELECT b.title FROM copies c JOIN books b ON c.book_id = b.id WHERE c.id = ?',
        (copy_id,)
    ).fetchone()
    return row['title'] if row else None


def _enrich_audit_row(db, row):
    """Attach `member` and `book` labels (best-effort) to an audit row."""
    row['member'] = None
    row['book'] = None
    etype, eid = row.get('entity_type'), row.get('entity_id')
    details = row.get('details') or ''

    try:
        if etype == 'member':
            row['member'] = _member_label(db, eid)
        elif etype == 'book':
            row['book'] = _book_title(db, eid)
        elif etype == 'copy':
            row['book'] = _book_title_from_copy(db, eid)
        elif etype == 'issue':
            iss = db.execute('''
                SELECT bi.member_id, c.book_id
                FROM book_issues bi JOIN copies c ON bi.copy_id = c.id
                WHERE bi.id = ?
            ''', (eid,)).fetchone()
            if iss:
                row['member'] = _member_label(db, iss['member_id'])
                row['book'] = _book_title(db, iss['book_id'])
        elif etype == 'reservation':
            r = db.execute(
                'SELECT member_id, book_id FROM reservations WHERE id = ?', (eid,)
            ).fetchone()
            if r:
                row['member'] = _member_label(db, r['member_id'])
                row['book'] = _book_title(db, r['book_id'])
        elif etype == 'fine':
            f = db.execute('''
                SELECT f.member_id, c.book_id
                FROM fines f
                JOIN book_returns br ON f.return_id = br.id
                JOIN book_issues bi ON br.issue_id = bi.id
                JOIN copies c ON bi.copy_id = c.id
                WHERE f.id = ?
            ''', (eid,)).fetchone()
            if f:
                row['member'] = _member_label(db, f['member_id'])
                row['book'] = _book_title(db, f['book_id'])

        # Several details strings carry a bare "Member ID: N" (issue/reserve);
        # resolve it to a name when we couldn't get the member another way.
        if not row['member']:
            mt = re.search(r'Member ID:\s*(\d+)', details)
            if mt:
                row['member'] = _member_label(db, int(mt.group(1)))
    except Exception:
        # Enrichment is best-effort; never let a lookup break the log view.
        pass

    return row
