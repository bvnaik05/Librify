from flask import Blueprint, render_template, request, session, jsonify, redirect, url_for
from app.database import get_db

portal_bp = Blueprint('portal', __name__, url_prefix='/portal')


# ── Auth helpers ──────────────────────────────────────────────────

def member_login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'member_id' not in session:
            return redirect(url_for('portal.login'))
        return f(*args, **kwargs)
    return decorated

def api_member_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'member_id' not in session:
            return jsonify({'error': 'Not logged in'}), 401
        return f(*args, **kwargs)
    return decorated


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
    return render_template('portal/login.html')

@portal_bp.route('/home')
@member_login_required
def home():
    return render_template('portal/home.html')

@portal_bp.route('/catalogue')
@member_login_required
def catalogue():
    return render_template('portal/catalogue.html')

@portal_bp.route('/history')
@member_login_required
def history():
    return render_template('portal/history.html')


# ── Auth API ──────────────────────────────────────────────────────

@portal_bp.route('/auth/login', methods=['POST'])
def auth_login():
    data = request.get_json() or {}
    member_code = (data.get('member_code') or '').strip().upper()
    phone = (data.get('phone') or '').strip()
    if not member_code or not phone:
        return jsonify({'error': 'Member code and phone are required'}), 400

    db = get_db()
    member = db.execute(
        'SELECT * FROM members WHERE member_code = ? AND phone = ?',
        (member_code, phone)
    ).fetchone()

    if not member:
        return jsonify({'error': 'Invalid member code or phone number'}), 401
    if member['status'] == 'Suspended':
        return jsonify({'error': 'Your account is suspended. Contact the library.'}), 403

    session['member_id']   = member['id']
    session['member_name'] = f"{member['first_name']} {member['last_name']}"
    session['member_code'] = member['member_code']
    return jsonify({'name': session['member_name'], 'code': session['member_code']})

@portal_bp.route('/auth/logout', methods=['POST'])
def auth_logout():
    session.pop('member_id', None)
    session.pop('member_name', None)
    session.pop('member_code', None)
    return jsonify({'ok': True})


# ── Member API ────────────────────────────────────────────────────

@portal_bp.route('/api/profile')
@api_member_required
def api_profile():
    db = get_db()
    m = db.execute('SELECT * FROM members WHERE id = ?', (session['member_id'],)).fetchone()
    if not m:
        return jsonify({'error': 'Member not found'}), 404
    return jsonify(dict(m))

@portal_bp.route('/api/my-issues')
@api_member_required
def api_my_issues():
    db = get_db()
    issues = db.execute('''
        SELECT bi.id, bi.issue_date, bi.due_date, bi.status,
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
    return jsonify([dict(i) for i in issues])

@portal_bp.route('/api/my-history')
@api_member_required
def api_my_history():
    db = get_db()
    history = db.execute('''
        SELECT bi.id, bi.issue_date, bi.due_date, bi.status,
               b.title, b.author,
               br.return_date, br.condition_at_return,
               COALESCE(SUM(f.amount), 0) AS fine_total,
               COALESCE(SUM(CASE WHEN f.status='Unpaid' THEN f.amount END), 0) AS fine_unpaid,
               CASE WHEN COUNT(f.id)=0 THEN NULL
                    WHEN SUM(CASE WHEN f.status='Unpaid' THEN 1 END) > 0 THEN 'Overdue'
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
@api_member_required
def api_my_fines():
    db = get_db()
    fines = db.execute('''
        SELECT f.id, f.fine_type, f.amount, f.status, f.paid_date,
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

@portal_bp.route('/api/catalogue')
@api_member_required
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

@portal_bp.route('/api/categories')
@api_member_required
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

@portal_bp.route('/api/waitlist', methods=['POST'])
@api_member_required
def api_join_waitlist():
    data = request.get_json() or {}
    book_id = data.get('book_id')
    if not book_id:
        return jsonify({'error': 'book_id required'}), 400
    db = get_db()
    existing = db.execute(
        "SELECT id FROM waitlist WHERE book_id=? AND member_id=? AND status='Waiting'",
        (book_id, session['member_id'])
    ).fetchone()
    if existing:
        return jsonify({'error': 'You are already on the waitlist for this book'}), 400

    # Check if they already have this book issued
    issued = db.execute('''
        SELECT bi.id FROM book_issues bi
        JOIN copies c ON bi.copy_id=c.id
        WHERE c.book_id=? AND bi.member_id=? AND bi.status='Active'
    ''', (book_id, session['member_id'])).fetchone()
    if issued:
        return jsonify({'error': 'You already have this book issued'}), 400

    db.execute(
        "INSERT INTO waitlist (book_id, member_id, requested_date, status) VALUES (?,?,date('now'),'Waiting')",
        (book_id, session['member_id'])
    )
    db.commit()
    return jsonify({'message': 'Added to waitlist'})

@portal_bp.route('/api/my-waitlist')
@api_member_required
def api_my_waitlist():
    db = get_db()
    rows = db.execute('''
        SELECT w.id, w.requested_date, w.status,
               b.title, b.author, b.available_copies
        FROM waitlist w JOIN books b ON w.book_id=b.id
        WHERE w.member_id=? ORDER BY w.requested_date DESC
    ''', (session['member_id'],)).fetchall()
    return jsonify([dict(r) for r in rows])
