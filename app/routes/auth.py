from flask import Blueprint, request, session, jsonify
from app.services import auth_service
from app.extensions import limiter

auth_bp = Blueprint('auth', __name__, url_prefix='/api/auth')

@auth_bp.route('/login', methods=['POST'])
@limiter.limit('10 per minute')   # throttle staff-login brute force
def login():
    data = request.get_json() or {}
    try:
        user = auth_service.login(data.get('username', ''), data.get('password', ''))
        session['user_id'] = user['id']
        session['username'] = user['username']
        session['role'] = user['role']
        session['full_name'] = user['full_name']
        return jsonify({
            'user_id': user['id'],
            'username': user['username'],
            'role': user['role'],
            'full_name': user['full_name']
        })
    except ValueError as e:
        return jsonify({'error': str(e)}), 401

@auth_bp.route('/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'message': 'Logged out'})
