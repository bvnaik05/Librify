from flask import Blueprint, render_template, redirect, url_for, session

pages_bp = Blueprint('pages', __name__)


@pages_bp.route('/')
def index():
    # The landing page is pure marketing copy — no database access — so it
    # renders identically whether the library has zero records or a million.
    return render_template('landing.html', signed_in='member_id' in session)


@pages_bp.route('/login')
def login():
    return redirect(url_for('portal.login'))


@pages_bp.route('/signup')
def signup():
    return redirect(url_for('portal.login', mode='signup'))


@pages_bp.route('/dashboard')
def dashboard():
    return render_template('dashboard.html')


@pages_bp.route('/books')
def books():
    return render_template('books.html')


@pages_bp.route('/members')
def members():
    return render_template('members.html')


@pages_bp.route('/circulation')
def circulation():
    return render_template('circulation.html')


@pages_bp.route('/fines')
def fines():
    return render_template('fines.html')


@pages_bp.route('/acquisition')
def acquisition():
    return render_template('acquisition.html')


@pages_bp.route('/reservations')
def reservations():
    return render_template('reservations.html')


@pages_bp.route('/audit')
def audit():
    return render_template('audit.html')
