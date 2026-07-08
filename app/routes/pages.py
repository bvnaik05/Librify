from functools import wraps

from flask import Blueprint, render_template, redirect, url_for, session

pages_bp = Blueprint('pages', __name__)


def staff_page(f):
    """Server-side guard for admin pages: send unauthenticated visitors to the
    staff login instead of serving the console shell. The page JS also checks
    /api/session, but guarding here means the HTML never ships to a stranger.
    """
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('pages.login'))
        return f(*args, **kwargs)
    return wrapper


@pages_bp.route('/')
def index():
    # Landing targets librarians. Before the library is set up the primary CTA
    # is the setup wizard; afterwards it's the librarian sign-in.
    from app.services import library_service
    return render_template('landing.html',
                           signed_in='member_id' in session,
                           configured=library_service.is_configured())


@pages_bp.route('/setup')
def setup():
    # First-run wizard. Once the library exists there's nothing to set up.
    from app.services import library_service
    from flask import current_app
    if library_service.is_configured():
        return redirect(url_for('pages.login'))
    # When Razorpay is configured, membership fees are collected online, so the
    # QR upload becomes optional (a nice-to-have fallback).
    return render_template('setup.html', razorpay_enabled=current_app.config.get('RAZORPAY_ENABLED', False))


@pages_bp.route('/login')
def login():
    # No library yet? The only way in is the setup wizard.
    from app.services import library_service
    if not library_service.is_configured():
        return redirect(url_for('pages.setup'))
    # Already signed in? Skip straight to the console.
    if 'user_id' in session:
        return redirect(url_for('pages.dashboard'))
    return render_template('login.html')


@pages_bp.route('/signup')
def signup():
    return redirect(url_for('portal.login', mode='signup'))


@pages_bp.route('/dashboard')
@staff_page
def dashboard():
    return render_template('dashboard.html')


@pages_bp.route('/books')
@staff_page
def books():
    return render_template('books.html')


@pages_bp.route('/members')
@staff_page
def members():
    return render_template('members.html')


@pages_bp.route('/circulation')
@staff_page
def circulation():
    return render_template('circulation.html')


@pages_bp.route('/fines')
@staff_page
def fines():
    return render_template('fines.html')


@pages_bp.route('/acquisition')
@staff_page
def acquisition():
    return render_template('acquisition.html')


@pages_bp.route('/reservations')
@staff_page
def reservations():
    return render_template('reservations.html')


@pages_bp.route('/audit')
@staff_page
def audit():
    return render_template('audit.html')


@pages_bp.route('/settings')
@staff_page
def settings():
    return render_template('settings.html')
