from flask import Blueprint, render_template, request, redirect, url_for, session
from app.services import auth_service

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        try:
            user = auth_service.login(
                request.form['username'],
                request.form['password']
            )
            # Store user info in session
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            session['full_name'] = user['full_name']
            return redirect(url_for('books.list_books'))
        except ValueError as e:
            error = str(e)
    return render_template('auth/login.html', error=error)

@auth_bp.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('auth.login'))