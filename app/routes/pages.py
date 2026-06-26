from flask import Blueprint, render_template, redirect, url_for, session

pages_bp = Blueprint('pages', __name__)


@pages_bp.route('/')
def index():
    if 'user_id' not in session:
        return redirect(url_for('pages.login'))
    return redirect(url_for('pages.dashboard'))


@pages_bp.route('/login')
def login():
    if 'user_id' in session:
        return redirect(url_for('pages.dashboard'))
    return render_template('login.html')


@pages_bp.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('pages.login'))
    return render_template('dashboard.html')


@pages_bp.route('/books')
def books():
    if 'user_id' not in session:
        return redirect(url_for('pages.login'))
    return render_template('books.html')


@pages_bp.route('/members')
def members():
    if 'user_id' not in session:
        return redirect(url_for('pages.login'))
    return render_template('members.html')


@pages_bp.route('/circulation')
def circulation():
    if 'user_id' not in session:
        return redirect(url_for('pages.login'))
    return render_template('circulation.html')


@pages_bp.route('/fines')
def fines():
    if 'user_id' not in session:
        return redirect(url_for('pages.login'))
    return render_template('fines.html')


@pages_bp.route('/acquisition')
def acquisition():
    if 'user_id' not in session:
        return redirect(url_for('pages.login'))
    return render_template('acquisition.html')
