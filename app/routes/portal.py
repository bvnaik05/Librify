from functools import wraps
from flask import Blueprint, render_template, request, session, jsonify, redirect, url_for, Response, current_app
from app.database import get_db
from app.extensions import limiter
import urllib.request, json as _json, re as _re

portal_bp = Blueprint('portal', __name__, url_prefix='/portal')


# ── Auth helpers ──────────────────────────────────────────────────

def member_login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'member_id' not in session:
            return redirect(url_for('portal.login', next=request.path))
        return f(*args, **kwargs)
    return wrapper

def api_member_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'member_id' not in session:
            return jsonify({'error': 'Not signed in'}), 401
        return f(*args, **kwargs)
    return wrapper


def membership_active_required(f):
    """Gate the portal proper (catalogue, loans, wordplay, recommendations)
    behind an active paid membership. A signed-in-but-unpaid member gets a 403
    with their current state so the front-end can route them to the payment or
    waiting screen."""
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'member_id' not in session:
            return jsonify({'error': 'Not signed in'}), 401
        from app.services import membership_service
        member = get_db().execute(
            'SELECT * FROM members WHERE id = ?', (session['member_id'],)
        ).fetchone()
        if not member:
            session.clear()
            return jsonify({'error': 'Not signed in'}), 401
        state = membership_service.membership_state(member)
        if state != 'active':
            return jsonify({'error': 'Membership not active', 'membership_state': state}), 403
        return f(*args, **kwargs)
    return wrapper


def _establish_session(member):
    """Log a member in. session.permanent + Flask's rolling cookie refresh
    keeps them signed in until they explicitly sign out."""
    session.clear()
    session.permanent = True
    session['member_id'] = member['id']
    session['member_name'] = member['name']
    session['member_code'] = member['member_code']
    if member.get('avatar_url'):
        session['member_avatar'] = member['avatar_url']


def _get_setting(key, default):
    """Mirrors circulation_service._get_setting — a fine record only exists
    once a book is returned, so member-facing screens that need to show a
    projected fine for a still-active overdue loan compute it from this
    setting rather than waiting for a DB row that doesn't exist yet."""
    from app.repositories import user_repository
    val = user_repository.get_setting(key)
    if val is None:
        return default
    try:
        return type(default)(val)
    except (ValueError, TypeError):
        return default


def member_page_active(f):
    """Page guard: send a signed-in-but-unpaid member to the payment screen so
    they never see the portal shell before their membership is active."""
    @wraps(f)
    @member_login_required
    def wrapper(*args, **kwargs):
        from app.services import membership_service
        member = get_db().execute(
            'SELECT * FROM members WHERE id = ?', (session['member_id'],)
        ).fetchone()
        if not member:
            session.clear()
            return redirect(url_for('portal.login'))
        if membership_service.membership_state(member) != 'active':
            return redirect(url_for('portal.membership'))
        return f(*args, **kwargs)
    return wrapper


# ── Pages ─────────────────────────────────────────────────────────

@portal_bp.route('/')
def index():
    if 'member_id' in session:
        return redirect(url_for('portal.home'))
    return redirect(url_for('portal.login'))

@portal_bp.route('/login')
def login():
    if 'member_id' in session:
        return redirect(url_for('portal.home'))
    return render_template(
        'portal/login.html',
        google_client_id=current_app.config.get('GOOGLE_CLIENT_ID', ''),
        mode=request.args.get('mode', 'signin'),
    )

@portal_bp.route('/membership')
@member_login_required
def membership():
    # The pay / awaiting-verification / rejected screen. Active members have
    # nothing to do here — send them into the portal.
    from app.services import membership_service
    member = get_db().execute(
        'SELECT * FROM members WHERE id = ?', (session['member_id'],)
    ).fetchone()
    if member and membership_service.membership_state(member) == 'active':
        return redirect(url_for('portal.home'))
    return render_template('portal/membership.html')

@portal_bp.route('/welcome')
@member_page_active
def welcome():
    # One-time reading-preferences onboarding, shown once right after a
    # membership activates. Already-onboarded members skip straight to home.
    member = get_db().execute(
        'SELECT onboarded_prefs FROM members WHERE id = ?', (session['member_id'],)
    ).fetchone()
    if member and member['onboarded_prefs']:
        return redirect(url_for('portal.home'))
    return render_template('portal/welcome.html')

@portal_bp.route('/home')
@member_page_active
def home():
    # First visit after activation → collect reading preferences once.
    member = get_db().execute(
        'SELECT onboarded_prefs FROM members WHERE id = ?', (session['member_id'],)
    ).fetchone()
    if member and not member['onboarded_prefs']:
        return redirect(url_for('portal.welcome'))
    return render_template('portal/home.html')

@portal_bp.route('/catalogue')
@member_page_active
def catalogue():
    return render_template('portal/catalogue.html')

@portal_bp.route('/history')
@member_page_active
def history():
    return render_template('portal/history.html')

@portal_bp.route('/profile')
@member_page_active
def profile():
    return render_template('portal/profile.html')

@portal_bp.route('/wordplay')
@member_page_active
def wordplay():
    return render_template('portal/wordplay.html')

# ── Auth API ──────────────────────────────────────────────────────

@portal_bp.route('/auth/signup', methods=['POST'])
@limiter.limit('10 per hour')     # cap new-account creation per IP
def auth_signup():
    from app.services import member_auth_service
    data = request.get_json() or {}
    try:
        member = member_auth_service.signup(
            data.get('name'), data.get('email'), data.get('password'),
            data.get('join_code'), data.get('phone'))
    except member_auth_service.AuthError as e:
        return jsonify({'error': str(e)}), e.status
    # New members sign in immediately and land on the payment screen — the
    # membership only activates once they pay and an admin verifies it.
    _establish_session(member)
    return jsonify(member), 201


@portal_bp.route('/auth/login', methods=['POST'])
@limiter.limit('15 per minute')   # throttle member-login brute force
def auth_login():
    from app.services import member_auth_service
    data = request.get_json() or {}
    try:
        # Legacy desk-registered members sign in with member code + phone;
        # self-service accounts use email + password.
        if data.get('member_code') or data.get('phone'):
            member = member_auth_service.login_with_member_code(
                data.get('member_code'), data.get('phone'))
        else:
            member = member_auth_service.login(data.get('email'), data.get('password'))
    except member_auth_service.AuthError as e:
        return jsonify({'error': str(e)}), e.status
    _establish_session(member)
    return jsonify(member)


@portal_bp.route('/auth/google', methods=['POST'])
@limiter.limit('20 per minute')   # bound token-verification calls per IP
def auth_google():
    from app.services import member_auth_service
    data = request.get_json() or {}
    try:
        member = member_auth_service.login_with_google(
            data.get('credential'), data.get('join_code'), data.get('phone'))
    except member_auth_service.AuthError as e:
        return jsonify({'error': str(e)}), e.status
    _establish_session(member)
    return jsonify(member)


@portal_bp.route('/auth/logout', methods=['POST'])
def auth_logout():
    session.clear()
    return jsonify({'ok': True})


# ── Membership payment & onboarding API ───────────────────────────
# These stay behind api_member_required (session only, NOT membership-active) so
# a signed-in-but-unpaid member can actually reach them to pay and onboard.

def _current_member():
    return get_db().execute(
        'SELECT * FROM members WHERE id = ?', (session['member_id'],)
    ).fetchone()


@portal_bp.route('/api/membership')
@api_member_required
def api_membership():
    """State + fee + QR for the payment screen."""
    from app.services import membership_service
    member = _current_member()
    if not member:
        session.clear()
        return jsonify({'error': 'Not signed in'}), 401
    view = membership_service.payment_view(member)
    view['member_name'] = session.get('member_name')
    return jsonify(view)


@portal_bp.route('/api/membership/pay', methods=['POST'])
@api_member_required
@limiter.limit('10 per hour')
def api_membership_pay():
    """Submit the UPI reference for manual verification (QR fallback path)."""
    from app.services import membership_service
    data = request.get_json() or {}
    try:
        return jsonify(membership_service.submit_payment(
            session['member_id'], data.get('upi_ref'))), 201
    except membership_service.MembershipError as e:
        return jsonify({'error': str(e)}), e.status


@portal_bp.route('/api/membership/razorpay/order', methods=['POST'])
@api_member_required
@limiter.limit('20 per hour')
def api_membership_rzp_order():
    """Create a Razorpay order; returns the params to open Checkout."""
    from app.services import membership_service
    try:
        return jsonify(membership_service.create_order(session['member_id'])), 201
    except membership_service.MembershipError as e:
        return jsonify({'error': str(e)}), e.status


@portal_bp.route('/api/membership/razorpay/verify', methods=['POST'])
@api_member_required
def api_membership_rzp_verify():
    """Verify the Checkout callback signature and activate the membership."""
    from app.services import membership_service
    data = request.get_json() or {}
    try:
        return jsonify(membership_service.confirm_razorpay(
            session['member_id'],
            data.get('razorpay_order_id'),
            data.get('razorpay_payment_id'),
            data.get('razorpay_signature'),
        ))
    except membership_service.MembershipError as e:
        return jsonify({'error': str(e)}), e.status


@portal_bp.route('/api/preferences', methods=['GET'])
@api_member_required
def api_get_preferences():
    from app.services import member_service
    prefs = member_service.get_preferences(session['member_id'])
    member = _current_member()
    prefs['onboarded'] = bool(member and member['onboarded_prefs'])
    return jsonify(prefs)


@portal_bp.route('/api/preferences', methods=['POST'])
@api_member_required
def api_save_preferences():
    from app.services import member_service
    data = request.get_json() or {}
    prefs = member_service.save_preferences(
        session['member_id'],
        category_ids=data.get('category_ids') or [],
        authors=data.get('authors') or [],
    )
    return jsonify({'ok': True, **prefs})


@portal_bp.route('/api/authors')
@api_member_required
def api_authors():
    """Distinct catalogue authors for the onboarding autocomplete."""
    db = get_db()
    q = request.args.get('q', '').strip()
    if q:
        rows = db.execute(
            "SELECT DISTINCT author FROM books WHERE author LIKE ? "
            "ORDER BY author LIMIT 20", (f'%{q}%',)
        ).fetchall()
    else:
        rows = db.execute(
            "SELECT DISTINCT author FROM books WHERE author != '' "
            "ORDER BY author LIMIT 50"
        ).fetchall()
    return jsonify([r['author'] for r in rows])


@portal_bp.route('/api/onboarding-categories')
@api_member_required
def api_onboarding_categories():
    """Genres for the onboarding chips (available even before membership is
    active, unlike the active-gated /api/categories)."""
    db = get_db()
    cats = db.execute('''
        SELECT c.id, c.name, COUNT(b.id) AS book_count
        FROM categories c JOIN books b ON b.category_id = c.id
        GROUP BY c.id ORDER BY book_count DESC
    ''').fetchall()
    return jsonify([dict(c) for c in cats])


# ── Member API ────────────────────────────────────────────────────

@portal_bp.route('/api/profile')
@membership_active_required
def api_profile():
    db = get_db()
    m = db.execute('SELECT * FROM members WHERE id = ?', (session['member_id'],)).fetchone()
    if not m:
        return jsonify({'error': 'Member not found'}), 404
    return jsonify(dict(m))

@portal_bp.route('/api/profile', methods=['POST'])
@membership_active_required
def api_update_profile():
    """Let a member fill in / correct their own contact details. Currently the
    phone number — validated through the same rule signup uses so it can never
    be saved blank or malformed. Lets legacy accounts (created before phone was
    mandatory) complete their record from the portal."""
    from app.services import member_auth_service
    data = request.get_json() or {}
    if 'phone' not in data:
        return jsonify({'error': 'Nothing to update'}), 400
    try:
        phone = member_auth_service.clean_phone(data.get('phone'))
    except member_auth_service.AuthError as e:
        return jsonify({'error': str(e)}), e.status
    db = get_db()
    db.execute('UPDATE members SET phone = ? WHERE id = ?', (phone, session['member_id']))
    db.commit()
    m = db.execute('SELECT * FROM members WHERE id = ?', (session['member_id'],)).fetchone()
    return jsonify(dict(m))


@portal_bp.route('/api/profile-summary')
@membership_active_required
def api_profile_summary():
    """Aggregate a member's whole borrowing behaviour into one payload for the
    profile page: membership, lifetime loan stats, punctuality, fines, favourite
    category and reservations."""
    from datetime import date
    from app.services import fine_credit_service
    db = get_db()
    mid = session['member_id']
    member = db.execute('SELECT * FROM members WHERE id = ?', (mid,)).fetchone()
    if not member:
        return jsonify({'error': 'Member not found'}), 404

    today = db.execute("SELECT date('now') AS d").fetchone()['d']

    # Loan history. days_overdue is computed by SQLite's julianday('now'), the
    # same expression api_my_issues uses — keeping both on the same clock
    # avoids the two screens disagreeing on the fine still accruing.
    loans = db.execute('''
        SELECT bi.status, bi.due_date, bi.renewal_count, br.return_date,
               CAST(julianday('now') - julianday(bi.due_date) AS INTEGER) as days_overdue
        FROM book_issues bi
        LEFT JOIN book_returns br ON br.issue_id = bi.id
        WHERE bi.member_id = ?
    ''', (mid,)).fetchall()

    active = [l for l in loans if l['status'] == 'Active']
    returned = [l for l in loans if l['status'] == 'Returned' and l['return_date']]
    returned_late = sum(1 for l in returned if l['due_date'] and l['return_date'] > l['due_date'])
    returned_on_time = len(returned) - returned_late
    punctuality = round(returned_on_time / len(returned) * 100) if returned else None

    # Fines already on record (only created once a book is returned).
    # Unpaid is net of any Wordplay waiver credit already applied.
    fines = db.execute('SELECT status, amount, waived FROM fines WHERE member_id = ?', (mid,)).fetchall()
    fines_total = sum(f['amount'] for f in fines)
    fines_unpaid = sum(f['amount'] - f['waived'] for f in fines if f['status'] == 'Unpaid')

    # Fine still accruing on active overdue loans — no DB row exists for this
    # yet, so it must be projected here to avoid looking fine-free while a
    # loan sits overdue (see api_my_issues for the same calculation per-loan).
    fine_per_day = _get_setting('fine_per_day', 5.0)
    fine_accruing = sum(
        l['days_overdue'] * fine_per_day
        for l in active if l['due_date'] and l['due_date'] < today
    )

    # Favourite category (most borrowed)
    fav = db.execute('''
        SELECT cat.name AS name, COUNT(*) AS c
        FROM book_issues bi
        JOIN copies cp ON bi.copy_id = cp.id
        JOIN books b ON cp.book_id = b.id
        JOIN categories cat ON b.category_id = cat.id
        WHERE bi.member_id = ?
        GROUP BY cat.name ORDER BY c DESC LIMIT 1
    ''', (mid,)).fetchone()

    # Reservations
    res_count = db.execute(
        "SELECT COUNT(*) AS c FROM waitlist WHERE member_id = ? AND status IN ('Waiting','Notified')",
        (mid,)
    ).fetchone()['c']

    expiry = member['membership_expiry']
    days_left = None
    if expiry:
        try:
            days_left = (date.fromisoformat(expiry) - date.today()).days
        except (ValueError, TypeError):
            days_left = None

    return jsonify({
        'member': dict(member),
        'days_left': days_left,
        'total_borrowed': len(loans),
        'on_loan': len(active),
        'overdue_now': sum(1 for l in active if l['due_date'] and l['due_date'] < today),
        'returned_total': len(returned),
        'returned_on_time': returned_on_time,
        'returned_late': returned_late,
        'punctuality': punctuality,
        'total_renewals': sum(l['renewal_count'] or 0 for l in loans),
        'fines_total': round(fines_total, 2),
        'fines_unpaid': round(fines_unpaid, 2),
        'fines_paid': round(fines_total - fines_unpaid, 2),
        'fines_accruing': round(fine_accruing, 2),
        'favourite_category': fav['name'] if fav else None,
        'reservations_active': res_count,
        'waiver_credit': fine_credit_service.wallet_balance(mid),
        'fines_waived': fine_credit_service.total_saved(mid),
    })


@portal_bp.route('/api/my-issues')
@membership_active_required
def api_my_issues():
    db = get_db()
    issues = db.execute('''
        SELECT bi.id, bi.issue_date, bi.due_date, bi.status, bi.renewal_count,
               b.title, b.author, b.isbn,
               CASE WHEN bi.due_date < date('now') AND bi.status='Active'
                    THEN 1 ELSE 0 END as is_overdue,
               CAST(julianday('now') - julianday(bi.due_date) AS INTEGER) as days_overdue
        FROM book_issues bi
        JOIN copies c ON bi.copy_id = c.id
        JOIN books b ON c.book_id = b.id
        WHERE bi.member_id = ? AND bi.status = 'Active'
        ORDER BY bi.due_date ASC
    ''', (session['member_id'],)).fetchall()
    fine_per_day = _get_setting('fine_per_day', 5.0)
    result = []
    for i in issues:
        row = dict(i)
        # No fine record exists until the book is returned — project what it
        # would be today so overdue loans don't look fine-free on the portal.
        row['projected_fine'] = row['days_overdue'] * fine_per_day if row['is_overdue'] else 0
        result.append(row)
    return jsonify(result)

def _member_owns_issue(issue_id):
    """Guard: the loan must exist and belong to the logged-in member."""
    db = get_db()
    row = db.execute(
        'SELECT member_id FROM book_issues WHERE id = ?', (issue_id,)
    ).fetchone()
    return bool(row) and row['member_id'] == session.get('member_id')


@portal_bp.route('/api/renew-eligibility/<int:issue_id>')
@membership_active_required
def api_renew_eligibility(issue_id):
    from app.services import circulation_service
    if not _member_owns_issue(issue_id):
        return jsonify({'error': 'Loan not found'}), 404
    # Members never get override — only the strict online-renewal rules apply.
    return jsonify(circulation_service.check_renewal_eligibility(issue_id, allow_override=False))


@portal_bp.route('/api/renew', methods=['POST'])
@membership_active_required
def api_renew():
    from app.services import circulation_service
    from app.services.circulation_service import RenewalNotAllowed
    data = request.get_json() or {}
    issue_id = data.get('issue_id')
    if not issue_id:
        return jsonify({'error': 'issue_id required'}), 400
    if not _member_owns_issue(issue_id):
        return jsonify({'error': 'Loan not found'}), 404
    try:
        return jsonify(circulation_service.renew_book(issue_id, allow_override=False))
    except RenewalNotAllowed as e:
        return jsonify({'error': str(e), 'reason': e.reason}), 400


@portal_bp.route('/api/my-history')
@membership_active_required
def api_my_history():
    db = get_db()
    history = db.execute('''
        SELECT bi.id, bi.issue_date, bi.due_date, bi.status,
               b.title, b.author,
               br.return_date, br.condition_at_return,
               COALESCE(SUM(f.amount), 0) AS fine_total,
               COALESCE(SUM(CASE WHEN f.status='Unpaid' THEN f.amount - f.waived END), 0) AS fine_unpaid,
               CASE WHEN COUNT(f.id)=0 THEN NULL
                    WHEN SUM(CASE WHEN f.status='Unpaid' THEN 1 END) > 0 THEN 'Unpaid'
                    ELSE 'Paid' END AS fine_status
        FROM book_issues bi
        JOIN copies c ON bi.copy_id = c.id
        JOIN books b ON c.book_id = b.id
        LEFT JOIN book_returns br ON br.issue_id = bi.id
        LEFT JOIN fines f ON f.return_id = br.id
        WHERE bi.member_id = ? AND bi.status = 'Returned'
        GROUP BY bi.id
        ORDER BY bi.issue_date DESC
    ''', (session['member_id'],)).fetchall()
    return jsonify([dict(h) for h in history])

@portal_bp.route('/api/my-fines')
@membership_active_required
def api_my_fines():
    db = get_db()
    fines = db.execute('''
        SELECT f.id, f.fine_type, f.amount, f.waived,
               ROUND(f.amount - f.waived, 2) AS payable, f.status, f.paid_date,
               b.title, b.author, br.return_date
        FROM fines f
        JOIN book_returns br ON f.return_id = br.id
        JOIN book_issues bi ON br.issue_id = bi.id
        JOIN copies c ON bi.copy_id = c.id
        JOIN books b ON c.book_id = b.id
        WHERE f.member_id = ?
        ORDER BY br.return_date DESC
    ''', (session['member_id'],)).fetchall()
    return jsonify([dict(f) for f in fines])

@portal_bp.route('/api/recommendation')
@membership_active_required
def api_recommendation():
    """One book to nudge the member to borrow next — 80% a title close to their
    taste, 20% a fresh pick to widen it. See recommendation_service."""
    from app.services import recommendation_service
    rec = recommendation_service.get_recommendation(session['member_id'])
    if not rec:
        return jsonify(None)
    return jsonify(rec)


@portal_bp.route('/api/catalogue')
@membership_active_required
def api_catalogue():
    db = get_db()
    q = request.args.get('q', '').strip()
    cat = request.args.get('category_id', '').strip()
    if q:
        books = db.execute('''
            SELECT b.*, c.name as category_name
            FROM books b LEFT JOIN categories c ON b.category_id = c.id
            WHERE b.title LIKE ? OR b.author LIKE ? OR b.isbn LIKE ?
            ORDER BY b.title
        ''', (f'%{q}%', f'%{q}%', f'%{q}%')).fetchall()
    elif cat:
        books = db.execute('''
            SELECT b.*, c.name as category_name
            FROM books b LEFT JOIN categories c ON b.category_id = c.id
            WHERE b.category_id = ? ORDER BY b.title
        ''', (cat,)).fetchall()
    else:
        books = db.execute('''
            SELECT b.*, c.name as category_name
            FROM books b LEFT JOIN categories c ON b.category_id = c.id
            ORDER BY c.name, b.title
        ''').fetchall()
    return jsonify([dict(b) for b in books])

@portal_bp.route('/api/cover/<int:cover_id>')
def api_cover(cover_id):
    """Same-origin proxy for an Open Library cover (see cover_service for why).
    Public + long-cached: book covers aren't secret and never change. Returns
    404 when there's no cover, so the front-end falls back to the gradient."""
    from app.services import cover_service
    data = cover_service.get_cover(cover_id)
    if not data:
        return '', 404
    resp = Response(data, mimetype='image/jpeg')
    resp.headers['Cache-Control'] = 'public, max-age=2592000, immutable'  # 30 days
    return resp


@portal_bp.route('/api/categories')
@membership_active_required
def api_categories():
    db = get_db()
    cats = db.execute('''
        SELECT c.id, c.name, COUNT(b.id) as book_count,
               SUM(b.available_copies) as available
        FROM categories c
        JOIN books b ON b.category_id = c.id
        GROUP BY c.id ORDER BY book_count DESC
    ''').fetchall()
    return jsonify([dict(c) for c in cats])

@portal_bp.route('/api/reserve', methods=['POST'])
@membership_active_required
def api_reserve():
    from app.services import reservation_service
    data = request.get_json() or {}
    book_id = data.get('book_id')
    if not book_id:
        return jsonify({'error': 'book_id required'}), 400
    try:
        return jsonify(reservation_service.reserve(book_id, session['member_id'])), 201
    except ValueError as e:
        return jsonify({'error': str(e)}), 400


@portal_bp.route('/api/reservations/<int:reservation_id>/cancel', methods=['POST'])
@membership_active_required
def api_cancel_reservation(reservation_id):
    from app.services import reservation_service
    try:
        # member_id enforces ownership — a member can only cancel their own.
        return jsonify(reservation_service.cancel(reservation_id, member_id=session['member_id']))
    except ValueError as e:
        return jsonify({'error': str(e)}), 400

@portal_bp.route('/api/my-reservations')
@membership_active_required
def api_my_reservations():
    from app.services import reservation_service
    rows = reservation_service.get_member_reservations(session['member_id'])
    return jsonify([dict(r) for r in rows])


# ── Wordplay (member mini-games) ──────────────────────────────────
# All puzzles are generated offline from the catalogue, deterministically by
# date, so the board is identical for every member each day (fair leaderboard)
# and rotates automatically at midnight. See wordplay_service.

def _wp_date():
    from datetime import date
    return date.today().isoformat()


@portal_bp.route('/api/wordplay/summary')
@membership_active_required
def api_wp_summary():
    from app.services import wordplay_service
    return jsonify(wordplay_service.summary(session['member_id']))


@portal_bp.route('/api/wordplay/leaderboard')
@membership_active_required
def api_wp_leaderboard():
    from app.services import wordplay_service
    return jsonify(wordplay_service.weekly_leaderboard(member_id=session['member_id']))


@portal_bp.route('/api/wordplay/oddbook')
@membership_active_required
def api_wp_oddbook():
    """Today's Odd Book puzzle. answer_id is included so the client can give
    instant Kahoot-style feedback; the score is still recomputed server-side on
    submit, so it can't be gamed for coins or the leaderboard."""
    from app.services import wordplay_service
    mid = session['member_id']
    return jsonify({
        'rounds': wordplay_service.generate_oddbook(_wp_date()),
        'round_seconds': wordplay_service.ROUND_SECONDS,
        'already_played': wordplay_service.has_played(mid, 'oddbook') is not None,
        'previous_score': wordplay_service.has_played(mid, 'oddbook'),
    })


@portal_bp.route('/api/wordplay/oddbook', methods=['POST'])
@membership_active_required
def api_wp_oddbook_submit():
    from app.services import wordplay_service
    data = request.get_json() or {}
    answers = data.get('answers') or []
    score, details = wordplay_service.score_oddbook(_wp_date(), answers)
    result = wordplay_service.record_play(session['member_id'], 'oddbook', score)
    return jsonify({**result, 'details': details})


@portal_bp.route('/api/wordplay/strands')
@membership_active_required
def api_wp_strands():
    """Today's puzzle (grid + every word's path for instant client validation),
    whether the member already played, and their running stats."""
    from app.services import strands_service, wordplay_service
    mid = session['member_id']
    puzzle = strands_service.public_puzzle(_wp_date())
    return jsonify({
        **(puzzle or {}),
        'already_played': wordplay_service.has_played(mid, 'strands') is not None,
        'stats': strands_service.member_stats(mid),
    })


@portal_bp.route('/api/wordplay/strands', methods=['POST'])
@membership_active_required
def api_wp_strands_submit():
    """Submit a finished (or abandoned) play: found words, solve time, hints
    used. Scores it, awards the daily coin and records the completion."""
    from app.services import strands_service
    data = request.get_json() or {}
    try:
        return jsonify(strands_service.submit(
            session['member_id'], _wp_date(),
            data.get('found') or [], data.get('time_seconds'), data.get('hints_used')))
    except ValueError as e:
        return jsonify({'error': str(e)}), 400


@portal_bp.route('/api/wordplay/strands/leaderboard')
@membership_active_required
def api_wp_strands_leaderboard():
    """Fastest solve today, longest current streaks, most puzzles solved."""
    from app.services import strands_service
    return jsonify(strands_service.leaderboard(session['member_id'], _wp_date()))


@portal_bp.route('/api/wordplay/strands/stats')
@membership_active_required
def api_wp_strands_stats():
    from app.services import strands_service
    return jsonify(strands_service.member_stats(session['member_id']))


@portal_bp.route('/api/wordplay/redeem', methods=['POST'])
@membership_active_required
def api_wp_redeem():
    from app.services import wordplay_service
    data = request.get_json() or {}
    try:
        return jsonify(wordplay_service.redeem_voucher(session['member_id'], data.get('tier')))
    except ValueError as e:
        return jsonify({'error': str(e)}), 400


@portal_bp.route('/api/wordplay/apply-credit', methods=['POST'])
@membership_active_required
def api_wp_apply_credit():
    """Apply the member's waiver wallet to their standing unpaid fines now."""
    from app.services import fine_credit_service
    return jsonify(fine_credit_service.apply_member_credit(session['member_id']))
