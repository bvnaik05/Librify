from functools import wraps
from flask import Blueprint, render_template, request, session, jsonify, redirect, url_for, Response, current_app
from app.database import get_db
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

@portal_bp.route('/profile')
@member_login_required
def profile():
    return render_template('portal/profile.html')

@portal_bp.route('/ebooks')
@member_login_required
def ebooks():
    return render_template('portal/ebooks.html')

@portal_bp.route('/reader/<int:book_id>')
@member_login_required
def reader(book_id):
    db = get_db()
    book = db.execute('SELECT id, title, author FROM books WHERE id=?', (book_id,)).fetchone()
    if not book:
        return "Book not found", 404
    gid = request.args.get('gid', '')
    return render_template('portal/reader.html', book=dict(book), gid=gid)

@portal_bp.route('/api/book-info/<int:book_id>')
@api_member_required
def api_book_info(book_id):
    """Return description + author bio for a book. Cached after first fetch."""
    import ssl
    db = get_db()

    # Serve from cache
    cached = db.execute(
        'SELECT description, author_bio FROM book_meta_cache WHERE book_id=?', (book_id,)
    ).fetchone()
    if cached:
        return jsonify({'description': cached['description'], 'author_bio': cached['author_bio']})

    book = db.execute('SELECT title, author, isbn FROM books WHERE id=?', (book_id,)).fetchone()
    if not book:
        return jsonify({'error': 'not found'}), 404

    ctx  = ssl.create_default_context()
    HDRS = {'User-Agent': 'Mozilla/5.0 (compatible; Librify/1.0)'}

    description = None
    author_bio  = None

    def wiki_summary(title):
        """Fetch Wikipedia page summary for a given title."""
        slug = urllib.request.quote(title.replace(' ', '_'))
        url  = f'https://en.wikipedia.org/api/rest_v1/page/summary/{slug}'
        req  = urllib.request.Request(url, headers=HDRS)
        with urllib.request.urlopen(req, timeout=8, context=ctx) as r:
            data = _json.loads(r.read())
        return data.get('extract', '').strip()

    # 1. Book description — Wikipedia is most reliable for classic literature
    for title_attempt in [book['title'],
                           _re.sub(r'\s*[;:,].*', '', book['title'])]:  # try shortened title too
        try:
            extract = wiki_summary(title_attempt)
            if extract and len(extract) > 60:
                # Trim to ~420 chars at sentence boundary to keep it spoiler-free
                if len(extract) > 440:
                    cut = extract[:440].rfind('.')
                    extract = extract[:cut + 1] if cut > 150 else extract[:440] + '…'
                description = extract
                break
        except Exception:
            continue

    # 2. Fallback — Google Books API
    if not description:
        try:
            q   = urllib.request.quote(f'intitle:{book["title"]} inauthor:{book["author"]}')
            url = f'https://www.googleapis.com/books/v1/volumes?q={q}&maxResults=1&langRestrict=en'
            req = urllib.request.Request(url, headers=HDRS)
            with urllib.request.urlopen(req, timeout=8, context=ctx) as r:
                data = _json.loads(r.read())
            items = data.get('items', [])
            if items:
                raw = _re.sub(r'<[^>]+>', '', items[0].get('volumeInfo', {}).get('description', '')).strip()
                if raw:
                    if len(raw) > 440:
                        cut = raw[:440].rfind('.')
                        raw = raw[:cut + 1] if cut > 150 else raw[:440] + '…'
                    description = raw
        except Exception:
            pass

    # 3. Author bio — Wikipedia summary for the author
    try:
        bio_extract = wiki_summary(book['author'])
        if bio_extract:
            # Keep only the first sentence
            first_sentence = bio_extract.split('.')[0].strip()
            author_bio = first_sentence + '.'
    except Exception:
        pass

    # 4. Fallback author bio from Open Library
    if not author_bio:
        try:
            author_q = urllib.request.quote(book['author'])
            url = f'https://openlibrary.org/search/authors.json?q={author_q}&limit=1'
            req = urllib.request.Request(url, headers=HDRS)
            with urllib.request.urlopen(req, timeout=6, context=ctx) as r:
                data = _json.loads(r.read())
            docs = data.get('docs', [])
            if docs:
                doc   = docs[0]
                birth = doc.get('birth_date', '')
                death = doc.get('death_date', '')
                dates = f' ({birth}–{death})' if birth else ''
                top   = doc.get('top_work', '')
                known = f', best known for <em>{top}</em>' if top else ''
                author_bio = f'{book["author"]}{dates} was a celebrated author{known}.'
        except Exception:
            pass

    # Persist
    db.execute(
        'INSERT OR REPLACE INTO book_meta_cache (book_id, description, author_bio) VALUES (?,?,?)',
        (book_id, description, author_bio)
    )
    db.commit()

    return jsonify({'description': description, 'author_bio': author_bio})


@portal_bp.route('/api/gutenberg-content/<int:book_id>')
def gutenberg_content(book_id):
    """Return cleaned book HTML + chapter list as JSON. Caches result in DB after first fetch."""
    import ssl
    db = get_db()

    # ── Serve from cache if available ───────────────────────────────
    cached = db.execute(
        'SELECT html, chapters FROM book_content_cache WHERE book_id=?', (book_id,)
    ).fetchone()
    if cached:
        return Response(
            f'{{"html":{_json.dumps(cached["html"])},"chapters":{cached["chapters"]}}}',
            content_type='application/json'
        )
    book = db.execute('SELECT title, author FROM books WHERE id=?', (book_id,)).fetchone()
    if not book:
        return jsonify({'error': 'not found'}), 404

    gid  = request.args.get('gid', '').strip()
    ctx  = ssl.create_default_context()
    HDRS = {'User-Agent': 'Mozilla/5.0 (compatible; Librify/1.0)',
            'Accept': 'text/html,application/xhtml+xml'}

    def fetch(url, timeout=14):
        req = urllib.request.Request(url, headers=HDRS)
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            return r.read().decode('utf-8', errors='replace')

    # ── Resolve read URL ────────────────────────────────────────────
    read_url = None
    if gid:
        for candidate in [
            f"https://www.gutenberg.org/cache/epub/{gid}/pg{gid}-images.html",
            f"https://www.gutenberg.org/files/{gid}/{gid}-h/{gid}-h.htm",
            f"https://www.gutenberg.org/files/{gid}/{gid}-h.html",
        ]:
            try:
                urllib.request.urlopen(
                    urllib.request.Request(candidate, headers=HDRS, method='HEAD'),
                    timeout=5, context=ctx)
                read_url = candidate
                break
            except Exception:
                continue

    if not read_url:
        try:
            q = urllib.request.quote(f"{book['title']} {book['author']}")
            with urllib.request.urlopen(
                    urllib.request.Request(f"https://gutendex.com/books/?search={q}&mime_type=text%2Fhtml", headers=HDRS),
                    timeout=8, context=ctx) as r:
                meta = _json.loads(r.read())
            fmts = (meta.get('results') or [{}])[0].get('formats', {})
            read_url = (fmts.get('text/html; charset=utf-8') or fmts.get('text/html')
                        or next((v for k, v in fmts.items() if 'html' in k), None))
        except Exception:
            pass

    if not read_url:
        return jsonify({'error': 'not_on_gutenberg'}), 404

    try:
        raw = fetch(read_url)
    except Exception as e:
        return jsonify({'error': str(e)}), 502

    # ── Rewrite relative URLs ────────────────────────────────────────
    base = 'https://www.gutenberg.org/' + read_url.split('gutenberg.org/')[-1].rsplit('/', 1)[0] + '/'
    def abs_url(m):
        attr, url = m.group(1), m.group(2)
        if url.startswith(('https://', 'http://', '//', '#', 'mailto:', 'data:')):
            return m.group(0)
        return attr + ('https://www.gutenberg.org' + url if url.startswith('/') else base + url)
    raw = _re.sub(r'((?:href|src|action)=["\'])([^"\']+)', abs_url, raw)

    # ── Strip Gutenberg preamble ─────────────────────────────────────
    # Cut everything before the START marker line
    marker = _re.search(r'\*{3}\s*START OF (?:THE |THIS )?PROJECT GUTENBERG', raw, _re.IGNORECASE)
    if marker:
        # Move past the enclosing tag
        after = raw[marker.end():]
        tag_end = after.find('>')
        raw = after[tag_end + 1:] if tag_end != -1 else after

    # Cut the END marker and everything after
    end_marker = _re.search(r'\*{3}\s*END OF (?:THE |THIS )?PROJECT GUTENBERG', raw, _re.IGNORECASE)
    if end_marker:
        # Walk back to opening tag
        chunk = raw[:end_marker.start()]
        last_tag = chunk.rfind('<')
        raw = raw[:last_tag] if last_tag != -1 else chunk

    # ── Extract <body> inner content only ───────────────────────────
    body_m = _re.search(r'<body[^>]*>(.*)</body>', raw, _re.IGNORECASE | _re.DOTALL)
    content = body_m.group(1) if body_m else raw

    # ── Tag headings with IDs and collect chapter list ───────────────
    chapters = []
    counter  = [0]
    def tag_heading(m):
        tag, attrs, inner = m.group(1), m.group(2), m.group(3)
        text = _re.sub(r'<[^>]+>', '', inner).strip()
        if not text or len(text) > 120:
            return m.group(0)
        # Skip if already has an id
        if 'id=' in attrs.lower():
            existing_id = _re.search(r'id=["\']([^"\']+)', attrs)
            if existing_id:
                chapters.append({'id': existing_id.group(1), 'title': text, 'level': int(tag[1])})
                return m.group(0)
        counter[0] += 1
        cid = f'ch-{counter[0]}'
        chapters.append({'id': cid, 'title': text, 'level': int(tag[1])})
        return f'<{tag} id="{cid}"{attrs}>{inner}</{tag}>'
    content = _re.sub(r'<(h[123])([^>]*)>(.*?)</h[123]>', tag_heading, content,
                      flags=_re.IGNORECASE | _re.DOTALL)

    chapters_json = _json.dumps(chapters)

    # ── Persist to cache ─────────────────────────────────────────────
    try:
        gid_int = int(gid) if gid else None
        db.execute(
            'INSERT OR REPLACE INTO book_content_cache (book_id, gutenberg_id, html, chapters) VALUES (?,?,?,?)',
            (book_id, gid_int, content, chapters_json)
        )
        db.commit()
    except Exception:
        pass

    return Response(
        f'{{"html":{_json.dumps(content)},"chapters":{chapters_json}}}',
        content_type='application/json'
    )


# ── Auth API ──────────────────────────────────────────────────────

@portal_bp.route('/auth/signup', methods=['POST'])
def auth_signup():
    from app.services import member_auth_service
    data = request.get_json() or {}
    try:
        member = member_auth_service.signup(
            data.get('name'), data.get('email'), data.get('password'))
    except member_auth_service.AuthError as e:
        return jsonify({'error': str(e)}), e.status
    _establish_session(member)
    return jsonify(member), 201


@portal_bp.route('/auth/login', methods=['POST'])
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
def auth_google():
    from app.services import member_auth_service
    data = request.get_json() or {}
    try:
        member = member_auth_service.login_with_google(data.get('credential'))
    except member_auth_service.AuthError as e:
        return jsonify({'error': str(e)}), e.status
    _establish_session(member)
    return jsonify(member)


@portal_bp.route('/auth/logout', methods=['POST'])
def auth_logout():
    session.clear()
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

@portal_bp.route('/api/profile-summary')
@api_member_required
def api_profile_summary():
    """Aggregate a member's whole borrowing behaviour into one payload for the
    profile page: membership, lifetime loan stats, punctuality, fines, favourite
    category, reservations and digital rentals."""
    from datetime import date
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
    fines = db.execute('SELECT status, amount FROM fines WHERE member_id = ?', (mid,)).fetchall()
    fines_total = sum(f['amount'] for f in fines)
    fines_unpaid = sum(f['amount'] for f in fines if f['status'] == 'Unpaid')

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

    # Reservations + digital rentals
    res_count = db.execute(
        "SELECT COUNT(*) AS c FROM waitlist WHERE member_id = ? AND status IN ('Waiting','Notified')",
        (mid,)
    ).fetchone()['c']
    rentals = db.execute('''
        SELECT COUNT(*) AS total,
               COALESCE(SUM(CASE WHEN status='Active' AND rental_end >= date('now') THEN 1 ELSE 0 END), 0) AS active
        FROM digital_rentals WHERE member_id = ?
    ''', (mid,)).fetchone()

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
        'rentals_total': rentals['total'],
        'rentals_active': rentals['active'],
    })


@portal_bp.route('/api/my-issues')
@api_member_required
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
@api_member_required
def api_renew_eligibility(issue_id):
    from app.services import circulation_service
    if not _member_owns_issue(issue_id):
        return jsonify({'error': 'Loan not found'}), 404
    # Members never get override — only the strict online-renewal rules apply.
    return jsonify(circulation_service.check_renewal_eligibility(issue_id, allow_override=False))


@portal_bp.route('/api/renew', methods=['POST'])
@api_member_required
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

@portal_bp.route('/api/reserve', methods=['POST'])
@api_member_required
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
@api_member_required
def api_cancel_reservation(reservation_id):
    from app.services import reservation_service
    try:
        # member_id enforces ownership — a member can only cancel their own.
        return jsonify(reservation_service.cancel(reservation_id, member_id=session['member_id']))
    except ValueError as e:
        return jsonify({'error': str(e)}), 400

def _gutenberg_lookup_network(title, author):
    """Call gutendex once and return (gutenberg_id or None)."""
    import ssl
    ctx   = ssl.create_default_context()
    query = urllib.request.quote(f"{title} {author}")
    url   = f"https://gutendex.com/books/?search={query}&mime_type=text%2Fhtml"
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; Librify/1.0)'})
        with urllib.request.urlopen(req, timeout=8, context=ctx) as resp:
            data = _json.loads(resp.read())
        results = data.get('results', [])
        if results:
            return results[0]['id']
    except Exception:
        pass
    return None


@portal_bp.route('/api/gutenberg-lookup')
@api_member_required
def api_gutenberg_lookup():
    """Per-book lookup — checks DB cache first, hits network only if unseen."""
    title   = request.args.get('title', '').strip()
    author  = request.args.get('author', '').strip()
    book_id = request.args.get('book_id', '').strip()
    if not title:
        return jsonify({'found': False})

    db = get_db()

    # Return cached result immediately
    if book_id:
        row = db.execute('SELECT gutenberg_id, gutenberg_checked FROM books WHERE id=?', (book_id,)).fetchone()
        if row and row['gutenberg_checked']:
            gid = row['gutenberg_id']
            return jsonify({'found': bool(gid), 'gutenberg_id': gid} if gid else {'found': False})

    # Network call
    gid = _gutenberg_lookup_network(title, author)

    # Persist result so we never call the network again for this book
    if book_id:
        db.execute('UPDATE books SET gutenberg_id=?, gutenberg_checked=1 WHERE id=?', (gid, book_id))
        db.commit()

    if gid:
        return jsonify({'found': True, 'gutenberg_id': gid})
    return jsonify({'found': False})


@portal_bp.route('/api/gutenberg-all')
@api_member_required
def api_gutenberg_all():
    """Return all books with their cached Gutenberg status in one query.
       For books not yet checked, returns them with checked=False so the
       client can fire individual lookups only for those.
    """
    db = get_db()
    rows = db.execute('''
        SELECT b.id, b.isbn, b.title, b.author, c.name as category_name,
               b.available_copies, b.gutenberg_id, b.gutenberg_checked
        FROM books b LEFT JOIN categories c ON b.category_id = c.id
        ORDER BY c.name, b.title
    ''').fetchall()
    return jsonify([dict(r) for r in rows])


@portal_bp.route('/api/digital-rent', methods=['POST'])
@api_member_required
def api_digital_rent():
    data    = request.get_json() or {}
    book_id = data.get('book_id')
    gutenberg_id = data.get('gutenberg_id')
    if not book_id:
        return jsonify({'error': 'book_id required'}), 400

    db = get_db()
    book = db.execute('SELECT id, title FROM books WHERE id=?', (book_id,)).fetchone()
    if not book:
        return jsonify({'error': 'Book not found'}), 404

    # Check for an already-active rental
    existing = db.execute(
        "SELECT id, rental_end FROM digital_rentals WHERE member_id=? AND book_id=? AND status='Active' AND rental_end >= date('now')",
        (session['member_id'], book_id)
    ).fetchone()
    if existing:
        return jsonify({'error': f"You already have an active rental until {existing['rental_end']}"}), 400

    db.execute(
        "INSERT INTO digital_rentals (member_id, book_id, gutenberg_id, rental_start, rental_end, amount, status) "
        "VALUES (?, ?, ?, date('now'), date('now','+7 days'), 15.0, 'Active')",
        (session['member_id'], book_id, gutenberg_id)
    )
    db.commit()
    return jsonify({'message': 'Rental activated for 7 days', 'amount': 15.0})


@portal_bp.route('/api/my-digital-rentals')
@api_member_required
def api_my_digital_rentals():
    db = get_db()
    rows = db.execute('''
        SELECT dr.id, dr.rental_start, dr.rental_end, dr.amount, dr.gutenberg_id, dr.status,
               b.title, b.author,
               CASE WHEN dr.rental_end >= date('now') AND dr.status='Active' THEN 1 ELSE 0 END as is_active
        FROM digital_rentals dr JOIN books b ON dr.book_id = b.id
        WHERE dr.member_id = ? ORDER BY dr.rental_start DESC
    ''', (session['member_id'],)).fetchall()
    return jsonify([dict(r) for r in rows])


@portal_bp.route('/api/my-reservations')
@api_member_required
def api_my_reservations():
    from app.services import reservation_service
    rows = reservation_service.get_member_reservations(session['member_id'])
    return jsonify([dict(r) for r in rows])
