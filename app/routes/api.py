from flask import Blueprint, jsonify, session, request
from app.repositories import book_repository, member_repository
from app.repositories import circulation_repository, user_repository
from app.services import circulation_service, member_service, acquisition_service
from app.services import reservation_service, reminder_service
from app.services.circulation_service import OverdueFineRequired, RenewalNotAllowed
from app.services.reservation_service import ReservationHold
from app.database import get_db
from app.utils import api_login_required, admin_required, require_fields, validate_enum
from datetime import date, timedelta
import urllib.request
import json as _json
import re
import os
import base64
import tempfile

# ── Category classifier (mirrors scripts/maintenance/fix_categories.py) ─────────────
_CAT_RULES = [
    ('Technology',        ['computer science', 'programming', 'software engineering', 'machine learning',
                           'artificial intelligence', 'data science', 'electronics', 'internet',
                           'computer programming', 'information technology']),
    ('Science',           ['physics', 'biology', 'chemistry', 'astronomy', 'cosmology', 'astrophysics',
                           'mathematics', 'natural history', 'geology', 'ecology', 'evolution',
                           'medicine', 'neuroscience', 'popular science']),
    ('Mystery',           ['mystery fiction', 'detective and mystery', 'detective fiction',
                           'crime fiction', 'thriller', 'suspense fiction', 'mystery and detective']),
    ('Biography',         ['biography', 'autobiography', 'memoir', 'personal memoirs']),
    ('History',           ['world history', 'ancient history', 'medieval history', 'military history',
                           'historical -- nonfiction', 'history -- general']),
    ('Arts',              ['art history', 'painting', 'sculpture', 'architecture', 'music theory',
                           'film studies', 'photography', 'theater', 'dance', 'design', 'visual arts']),
    ('Philosophy',        ['philosophy', 'ethics', 'stoicism', 'logic', 'metaphysics', 'existentialism',
                           'self-help', 'personal development', 'motivation', 'mindfulness', 'theology']),
    ('Indian Literature', ['indian literature', 'bengali fiction', 'hindi fiction', 'marathi fiction',
                           'tamil fiction', 'telugu fiction', 'kannada fiction', 'malayalam fiction']),
    ('Classic Literature',['classic literature', 'classics', '19th century fiction', 'victorian fiction',
                           'ancient literature', 'greek literature', 'latin literature', 'epic poetry']),
    ('Modern Fiction',    ['science fiction', 'fantasy fiction', 'dystopian fiction', 'dystopia',
                           'speculative fiction', 'space opera', 'urban fantasy', 'epic fantasy']),
    ('Fiction',           ['fiction', 'young adult fiction', 'romance fiction', 'adventure fiction',
                           'horror fiction', 'literary fiction', 'historical fiction', 'short stories']),
]
_CAT_SINGLE = [
    ('Technology',        ['technology', 'computing', 'programming', 'software']),
    ('Science',           ['physics', 'biology', 'chemistry', 'astronomy', 'mathematics', 'geology', 'medicine']),
    ('Mystery',           ['mystery', 'detective', 'thriller', 'suspense', 'noir']),
    ('Biography',         ['biography', 'autobiography', 'memoir']),
    ('History',           ['history', 'historical']),
    ('Arts',              ['art', 'painting', 'music', 'architecture', 'photography', 'cinema', 'theatre']),
    ('Philosophy',        ['philosophy', 'ethics', 'stoicism', 'existentialism', 'mindfulness']),
    ('Indian Literature', ['bengali', 'hindi', 'marathi', 'tamil', 'telugu', 'kannada', 'malayalam']),
    ('Classic Literature',['classic', 'victorian', 'classics']),
    ('Modern Fiction',    ['science fiction', 'fantasy', 'dystopia', 'speculative']),
    ('Fiction',           ['fiction', 'novel', 'romance', 'adventure', 'horror']),
]

_INDIAN_AUTHORS = {
    'rabindranath tagore', 'tagore', 'premchand', 'munshi premchand', 'mulk raj anand',
    'r.k. narayan', 'arundhati roy', 'amitav ghosh', 'salman rushdie',
    'vikram seth', 'chetan bhagat', 'devdutt pattanaik',
}
_NONFICTION_SIGNALS = [
    ('Technology',  ['computer science', 'programming', 'software engineering', 'machine learning',
                     'artificial intelligence', 'data science', 'electronics', 'information technology']),
    ('Science',     ['popular science', 'cosmology', 'astrophysics', 'neuroscience', 'natural history',
                     'cell biology', 'cancer research', 'physics', 'biology', 'chemistry',
                     'astronomy', 'mathematics', 'geology', 'medicine']),
    ('Biography',   ['biography & autobiography', 'biography and autobiography', 'autobiography',
                     'personal memoirs', 'composers -- biography', 'musicians -- biography']),
    ('History',     ['world history', 'ancient history', 'medieval history', 'military history',
                     'history -- general', 'world factbook', 'political science']),
    ('Philosophy',  ['philosophy -- general', 'ethics -- general', 'stoic philosophy',
                     'self-help', 'personal development', 'habit breaking', 'behavior modification',
                     'mindfulness', 'motivation', 'stoicism']),
    ('Arts',        ['art history', 'visual arts', 'music theory', 'film studies',
                     'photography -- art', 'architecture -- history']),
]
_FICTION_GENRE = [
    ('Mystery',       ['detective and mystery stories', 'mystery fiction', 'detective fiction',
                       'crime fiction', 'thriller', 'mystery', 'detective', 'suspense', 'noir']),
    ('Modern Fiction',['science fiction', 'fantasy fiction', 'dystopian fiction', 'dystopia',
                       'speculative fiction', 'space opera', 'urban fantasy', 'high fantasy',
                       'comic science fiction', 'fantasy']),
]

def _classify_subjects(subjects, year=None, author=''):
    """Map Open Library subjects list → library category name."""
    text = ' | '.join(s.lower() for s in subjects)
    author_l = (author or '').lower()

    # Indian Literature by author
    if any(a in author_l for a in _INDIAN_AUTHORS):
        return 'Indian Literature'
    if any(kw in text for kw in ['indian literature', 'bengali fiction', 'hindi fiction', 'bengali literature']):
        return 'Indian Literature'

    # Non-fiction signals (any year)
    for category, signals in _NONFICTION_SIGNALS:
        for sig in signals:
            if ' ' in sig:
                if sig in text:
                    return category
            else:
                if re.search(r'\b' + re.escape(sig) + r'\b', text):
                    return category

    # Pre-1923 → Classic Literature (OL subjects too noisy for old fiction)
    if year and year < 1923:
        return 'Classic Literature'

    # "classics" subject → Classic Literature even without year
    if re.search(r'\bclassics?\b', text):
        return 'Classic Literature'

    # Post-1923 fiction genre signals
    for category, signals in _FICTION_GENRE:
        for sig in signals:
            if ' ' in sig:
                if sig in text:
                    return category
            else:
                if re.search(r'\b' + re.escape(sig) + r'\b', text):
                    return category

    # Pre-1950 fiction → Classic Literature
    if year and year < 1950 and 'fiction' in text:
        return 'Classic Literature'

    return 'Fiction'

def _resolve_category_id(subjects, year=None):
    """Return DB category_id for the given OL subjects, or None."""
    cat_name = _classify_subjects(subjects, year)
    db = get_db()
    row = db.execute('SELECT id FROM categories WHERE name = ?', (cat_name,)).fetchone()
    return row['id'] if row else None

api_bp = Blueprint('api', __name__, url_prefix='/api')

@api_bp.errorhandler(Exception)
def handle_error(e):
    import traceback
    traceback.print_exc()
    return jsonify({'error': str(e)}), 500

def _uid():
    """Return current user_id; fall back to 1 when auth is bypassed."""
    return session.get('user_id', 1)

# ── Public ──────────────────────────────────────────────────────

@api_bp.route('/books')
@api_login_required
def get_books():
    category_id = request.args.get('category_id')
    db = get_db()
    if category_id:
        books = db.execute('''
            SELECT b.*, c.name as category_name
            FROM books b LEFT JOIN categories c ON b.category_id = c.id
            WHERE b.category_id = ? ORDER BY b.title
        ''', (category_id,)).fetchall()
    else:
        books = db.execute('''
            SELECT b.*, c.name as category_name
            FROM books b LEFT JOIN categories c ON b.category_id = c.id
            ORDER BY c.name, b.title
        ''').fetchall()
    return jsonify([dict(b) for b in books])


@api_bp.route('/books/isbn-lookup')
@api_login_required
def isbn_lookup():
    isbn = request.args.get('isbn', '').strip().replace('-', '').replace(' ', '')
    if not isbn:
        return jsonify({'error': 'ISBN is required'}), 400

    # Check if book already exists in our database
    db = get_db()
    existing = db.execute(
        'SELECT id, title, author, total_copies FROM books WHERE isbn = ?', (isbn,)
    ).fetchone()
    if existing:
        return jsonify({
            'exists': True,
            'book_id': existing['id'],
            'title': existing['title'],
            'author': existing['author'],
            'total_copies': existing['total_copies'],
        })

    # Fetch from Open Library
    try:
        url = f'https://openlibrary.org/search.json?q=isbn:{isbn}&fields=title,author_name,publisher,first_publish_year,subject,number_of_pages_median,edition_count'
        req = urllib.request.Request(url, headers={'User-Agent': 'Librify/1.0'})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = _json.loads(resp.read().decode())
    except Exception as e:
        return jsonify({'error': f'Could not reach Open Library: {str(e)}'}), 502

    docs = data.get('docs', [])
    if not docs:
        return jsonify({'error': 'No book found for this ISBN'}), 404

    doc = docs[0]
    subjects = doc.get('subject', [])
    year = doc.get('first_publish_year')
    genre = next((s for s in subjects if len(s) < 40), subjects[0] if subjects else '')
    category_id = _resolve_category_id(subjects, year)

    result = {
        'exists': False,
        'isbn': isbn,
        'title': doc.get('title', ''),
        'author': ', '.join(doc.get('author_name', [])),
        'publisher': (doc.get('publisher') or [''])[0],
        'year': year,
        'subject': genre,
        'category_id': category_id,
        'cover_url': f'https://covers.openlibrary.org/b/isbn/{isbn}-M.jpg',
    }
    return jsonify(result)


def _lookup_isbn_data(isbn):
    """Internal ISBN lookup used by both the API endpoint and scan-bill."""
    isbn = isbn.strip().replace('-', '').replace(' ', '')
    if not isbn:
        return None
    db = get_db()
    existing = db.execute(
        'SELECT id, title, author, total_copies FROM books WHERE isbn = ?', (isbn,)
    ).fetchone()
    if existing:
        return {
            'exists': True,
            'isbn': isbn,
            'book_id': existing['id'],
            'title': existing['title'],
            'author': existing['author'],
            'total_copies': existing['total_copies'],
            'cover_url': f'https://covers.openlibrary.org/b/isbn/{isbn}-M.jpg',
        }
    try:
        url = f'https://openlibrary.org/search.json?q=isbn:{isbn}&fields=title,author_name,publisher,first_publish_year,subject'
        req = urllib.request.Request(url, headers={'User-Agent': 'Librify/1.0'})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = _json.loads(resp.read().decode())
        docs = data.get('docs', [])
        if not docs:
            return None
        doc = docs[0]
        subjects = doc.get('subject', [])
        year = doc.get('first_publish_year')
        genre = next((s for s in subjects if len(s) < 40), subjects[0] if subjects else '')
        category_id = _resolve_category_id(subjects, year)
        return {
            'exists': False,
            'isbn': isbn,
            'title': doc.get('title', ''),
            'author': ', '.join(doc.get('author_name', [])),
            'publisher': (doc.get('publisher') or [''])[0],
            'year': year,
            'subject': genre,
            'category_id': category_id,
            'cover_url': f'https://covers.openlibrary.org/b/isbn/{isbn}-M.jpg',
        }
    except Exception:
        return None


def _extract_isbns_from_text(text):
    """
    Parse OCR text and return list of {isbn, quantity} dicts.
    Handles common OCR misreads (O→0, l/I→1, S→5, B→8).
    """
    def fix_ocr(s):
        return s.replace('O', '0').replace('o', '0').replace('l', '1') \
                .replace('I', '1').replace('S', '5').replace('B', '8') \
                .replace(' ', '').replace('-', '').replace('–', '')

    def strip_prices(s):
        """Remove all price-like patterns from a string."""
        # Currency symbol + amount: ₹8,990.00 / $199
        s = re.sub(r'[₹$£€]\s*[\d,]+\.?\d*', ' ', s)
        # Rs. prefix: Rs.899 / Rs 1,592
        s = re.sub(r'\bRs\.?\s*[\d,]+\.?\d*', ' ', s, flags=re.IGNORECASE)
        # Comma-separated thousands (no currency prefix): 8,990.00 / 12,707
        s = re.sub(r'\b\d{1,3}(?:,\d{3})+\.?\d*\b', ' ', s)
        # Plain decimal amounts: 899.00 / 425.00
        s = re.sub(r'\b\d+\.\d{2}\b', ' ', s)
        # Percentages: 15%
        s = re.sub(r'\d+\s*%', ' ', s)
        return s

    def qty_from_line(line, isbn):
        """
        Extract quantity from the same OCR line as the ISBN.
        After stripping the ISBN and all price patterns, returns the first
        standalone 1–3-digit integer (quantities are never 4+ digits).
        Returns None if nothing found.
        """
        clean = strip_prices(line.replace(isbn, ' '))
        nums = re.findall(r'\b([1-9]\d{0,2})\b', clean)
        return int(nums[0]) if nums else None

    lines = text.split('\n')
    results = []
    seen = set()

    # Bare 13-digit ISBN (most reliable in invoice tables — no label needed)
    bare13_re = re.compile(r'\b(97[89]\d{10})\b')
    # ISBN-13 with optional label + separators
    isbn13_re = re.compile(r'(?:ISBN[-:\s]*)?(97[89][\d\s\-]{10,16})', re.IGNORECASE)
    # ISBN-10 with optional label
    isbn10_re = re.compile(r'(?:ISBN[-:\s]*)?(\d[\d\s\-]{8,11}[\dXx])', re.IGNORECASE)
    # Keyword-prefixed quantity (e.g. "Qty: 5")
    kw_qty_re = re.compile(
        r'(?:qty|quantity|nos?|copies|pcs?)\s*[:\-]?\s*(\d+)'
        r'|(\d+)\s*(?:qty|copies|nos?|pcs?)',
        re.IGNORECASE
    )

    for i, line in enumerate(lines):
        for pattern in [bare13_re, isbn13_re, isbn10_re]:
            for m in pattern.finditer(line):
                raw = fix_ocr(m.group(1))
                digits = re.sub(r'\D', '', raw)
                if len(digits) == 13 and digits.startswith(('978', '979')):
                    isbn = digits
                elif len(digits) == 10:
                    isbn = digits
                else:
                    continue
                if isbn in seen:
                    continue
                seen.add(isbn)

                # 1. Try keyword qty on same line first ("Qty: 5", "5 copies", etc.)
                qm = kw_qty_re.search(line)
                if qm:
                    qty = int(qm.group(1) or qm.group(2))
                else:
                    # 2. Bare number on the SAME line (standard invoice table column)
                    qty = qty_from_line(line, isbn)
                    if qty is None:
                        # 3. Expand to ±1 line only — avoids picking up neighbour rows
                        narrow = '\n'.join(lines[max(0, i-1):i+2])
                        qm2 = kw_qty_re.search(narrow)
                        if qm2:
                            qty = int(qm2.group(1) or qm2.group(2))
                        else:
                            qty = qty_from_line(narrow, isbn) or 1

                results.append({'isbn': isbn, 'quantity': qty})

    return results


@api_bp.route('/books/scan-bill', methods=['POST'])
@api_login_required
def scan_bill():
    if 'bill' not in request.files:
        return jsonify({'error': 'No image file provided (field name: bill)'}), 400

    file = request.files['bill']
    if not file.filename:
        return jsonify({'error': 'Empty filename'}), 400

    # Save to temp file
    suffix = os.path.splitext(file.filename)[1] or '.jpg'
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    try:
        file.save(tmp.name)
        tmp.close()

        # Run Tesseract OCR with preprocessing for photos/scans
        try:
            import pytesseract
            from PIL import Image, ImageEnhance
            pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

            img = Image.open(tmp.name)

            # Ensure RGB before processing
            if img.mode not in ('RGB', 'RGBA', 'L'):
                img = img.convert('RGB')
            if img.mode == 'RGBA':
                img = img.convert('RGB')

            # Upscale small images — Tesseract accuracy degrades below ~150 DPI
            w, h = img.size
            if max(w, h) < 2000:
                scale = 2000 / max(w, h)
                img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)

            # Convert to grayscale and boost contrast + sharpness
            gray = img.convert('L')
            gray = ImageEnhance.Contrast(gray).enhance(1.8)
            gray = ImageEnhance.Sharpness(gray).enhance(2.0)

            # Run with three PSM modes and combine unique output
            # PSM 3 = auto, PSM 6 = uniform block, PSM 11 = sparse text (best for tables)
            seen_texts = set()
            parts = []
            for psm in ('--psm 11 --oem 3', '--psm 6 --oem 3', '--psm 3 --oem 3'):
                t = pytesseract.image_to_string(gray, config=psm)
                if t.strip() and t not in seen_texts:
                    seen_texts.add(t)
                    parts.append(t)

            raw_text = '\n'.join(parts)
        except ImportError:
            return jsonify({'error': 'pytesseract is not installed. Run: pip install pytesseract'}), 503
        except Exception as e:
            return jsonify({'error': f'OCR failed: {str(e)}'}), 500

    finally:
        try:
            os.unlink(tmp.name)
        except Exception:
            pass

    if not raw_text.strip():
        return jsonify({'error': 'OCR extracted no text from the image', 'raw_text': raw_text}), 422

    # Extract ISBNs + quantities from OCR text
    found = _extract_isbns_from_text(raw_text)

    if not found:
        return jsonify({
            'error': 'No ISBNs found in the bill',
            'raw_text': raw_text,
            'hint': 'Make sure the bill image is clear and contains ISBN numbers'
        }), 422

    # Lookup each ISBN (with 0.3s delay to be polite to Open Library)
    import time
    books = []
    for item in found:
        data = _lookup_isbn_data(item['isbn'])
        if data:
            data['quantity'] = item['quantity']
        else:
            # ISBN found in bill but not in DB or Open Library — include as unresolved
            data = {
                'exists': False,
                'isbn': item['isbn'],
                'title': '',
                'author': '',
                'publisher': '',
                'quantity': item['quantity'],
                'unresolved': True,
            }
        books.append(data)
        time.sleep(0.3)

    matched = sum(1 for b in books if not b.get('unresolved'))
    return jsonify({
        'raw_text': raw_text,
        'books': books,
        'total_found': len(found),
        'matched': matched,
    })


@api_bp.route('/publishers/find-or-create', methods=['POST'])
@api_login_required
def find_or_create_publisher():
    data = request.get_json() or {}
    name = (data.get('name') or '').strip()
    if not name:
        return jsonify({'error': 'name is required'}), 400
    db = get_db()
    row = db.execute('SELECT id FROM publishers WHERE name = ?', (name,)).fetchone()
    if row:
        return jsonify({'id': row['id']})
    db.execute('INSERT INTO publishers (name) VALUES (?)', (name,))
    db.commit()
    row = db.execute('SELECT id FROM publishers WHERE name = ?', (name,)).fetchone()
    return jsonify({'id': row['id']}), 201


@api_bp.route('/books/search')
@api_login_required
def search_books():
    query = request.args.get('q', '').strip()
    if not query:
        return jsonify({'error': 'Search query is required'}), 400
    results = book_repository.search_books(query)
    return jsonify([dict(b) for b in results])


@api_bp.route('/books/<int:book_id>/copies')
@api_login_required
def get_copies(book_id):
    copies = book_repository.get_copies_for_book(book_id)
    return jsonify([dict(c) for c in copies])


@api_bp.route('/categories')
@api_login_required
def get_categories():
    db = get_db()
    categories = db.execute('SELECT * FROM categories ORDER BY name').fetchall()
    return jsonify([dict(c) for c in categories])


@api_bp.route('/session')
def get_session():
    # Reflects the real staff session. Kept public (no decorator) so the admin
    # UI can ask "am I logged in?" and redirect to /login when the answer is no.
    if 'user_id' not in session:
        return jsonify({'logged_in': False})
    return jsonify({
        'logged_in': True,
        'user_id': session['user_id'],
        'username': session.get('username'),
        'role': session.get('role'),
        'full_name': session.get('full_name'),
    })


# ── Stats / Overdue ─────────────────────────────────────────────

@api_bp.route('/stats')
@api_login_required
def get_stats():
    db = get_db()
    total_books = db.execute('SELECT COUNT(*) as count FROM books').fetchone()['count']
    total_copies = db.execute('SELECT COUNT(*) as count FROM copies').fetchone()['count']
    available_copies = db.execute(
        "SELECT COUNT(*) as count FROM copies WHERE status = 'Available'"
    ).fetchone()['count']
    issued_copies = db.execute(
        "SELECT COUNT(*) as count FROM copies WHERE status = 'Issued'"
    ).fetchone()['count']
    # Active issues past due date
    active_overdue = db.execute(
        "SELECT COUNT(*) as count FROM book_issues WHERE status = 'Active' AND due_date < date('now')"
    ).fetchone()['count']
    # Members with unpaid fines (unresolved overdue situations from returned books)
    unpaid_fine_members = db.execute(
        "SELECT COUNT(DISTINCT member_id) as count FROM fines WHERE status = 'Unpaid'"
    ).fetchone()['count']
    # Total unique members with any unresolved overdue situation
    overdue = db.execute('''
        SELECT COUNT(DISTINCT member_id) as count FROM (
            SELECT member_id FROM book_issues WHERE status = 'Active' AND due_date < date('now')
            UNION
            SELECT member_id FROM fines WHERE status = 'Unpaid'
        )
    ''').fetchone()['count']
    unpaid_fines = db.execute(
        "SELECT COALESCE(SUM(amount - waived), 0) as total, COUNT(*) as count FROM fines WHERE status = 'Unpaid'"
    ).fetchone()
    total_members = db.execute(
        "SELECT COUNT(*) as count FROM members WHERE status = 'Active'"
    ).fetchone()['count']
    issued_today = db.execute(
        "SELECT COUNT(*) as count FROM book_issues WHERE issue_date = date('now')"
    ).fetchone()['count']
    returned_today = db.execute(
        "SELECT COUNT(*) as count FROM book_returns WHERE return_date = date('now')"
    ).fetchone()['count']
    return jsonify({
        'total_books': total_books,
        'total_copies': total_copies,
        'available_copies': available_copies,
        'issued_copies': issued_copies,
        'overdue_issues': overdue,
        'active_overdue': active_overdue,
        'unpaid_fine_members': unpaid_fine_members,
        'unpaid_fines_total': unpaid_fines['total'],
        'unpaid_fines_count': unpaid_fines['count'],
        'active_members': total_members,
        'issued_today': issued_today,
        'returned_today': returned_today
    })


@api_bp.route('/overdue')
@api_login_required
def get_overdue():
    db = get_db()
    threshold = int(user_repository.get_setting('overdue_suspend_days', 40))
    overdue = db.execute('''
        SELECT bi.id, bi.due_date, bi.issue_date,
               m.first_name, m.last_name, m.member_code, m.phone,
               m.status as member_status,
               b.title, b.isbn,
               CAST(julianday('now') - julianday(bi.due_date) AS INTEGER) as days_overdue
        FROM book_issues bi
        JOIN members m ON bi.member_id = m.id
        JOIN copies c ON bi.copy_id = c.id
        JOIN books b ON c.book_id = b.id
        WHERE bi.status = 'Active' AND bi.due_date < date('now')
        ORDER BY bi.due_date ASC
    ''').fetchall()

    # These are overdue LOANS, not fine records — no fine ROW exists in the
    # fines table until the book is actually returned (that's when it's
    # billed and becomes payable). We still surface the fine that is
    # *accruing* day by day, at the same rate return processing will charge,
    # so this never reads as "no fine" — it reads as "not billed yet".
    fine_per_day = float(user_repository.get_setting('fine_per_day') or 5.0)

    result = []
    for o in overdue:
        row = dict(o)
        days = row['days_overdue'] or 0
        row['days_until_suspension'] = max(0, threshold - days)
        row['accruing_fine'] = round(days * fine_per_day, 2)
        if row['member_status'] == 'Suspended' or days >= threshold:
            row['escalation'] = 'Suspended'
        elif days >= threshold * 0.75:
            row['escalation'] = 'Final notice'
        else:
            row['escalation'] = 'Overdue'
        result.append(row)
    return jsonify(result)


# ── Members ─────────────────────────────────────────────────────

@api_bp.route('/members')
@api_login_required
def get_members():
    status_filter = request.args.get('status')
    db = get_db()
    if status_filter:
        members = db.execute(
            'SELECT * FROM members WHERE status = ? ORDER BY first_name',
            (status_filter,)
        ).fetchall()
    else:
        members = member_repository.get_all_members()
    return jsonify([dict(m) for m in members])


@api_bp.route('/members/pending')
@api_login_required
def get_pending_members():
    """The verification queue — members who have paid and submitted a UPI
    reference, awaiting manual payment verification."""
    from app.services import membership_service
    rows = membership_service.pending_payments()
    return jsonify([dict(r) for r in rows])


@api_bp.route('/members/<int:member_id>/verify-payment', methods=['POST'])
@api_login_required
def verify_member_payment(member_id):
    """Approve: confirm the payment was received, activating the membership."""
    from app.services import membership_service
    data = request.get_json(silent=True) or {}
    try:
        result = membership_service.verify_payment(
            member_id, _uid(), approve=True, note=data.get('note'))
        return jsonify({'message': 'Payment verified — membership activated', **result})
    except membership_service.MembershipError as e:
        return jsonify({'error': str(e)}), e.status


@api_bp.route('/members/<int:member_id>/reject', methods=['POST'])
@api_login_required
def reject_member(member_id):
    """Decline the pending payment; the member stays Pending and can retry with a
    corrected reference."""
    from app.services import membership_service
    data = request.get_json(silent=True) or {}
    try:
        membership_service.verify_payment(member_id, _uid(), approve=False, note=data.get('note'))
        return jsonify({'message': 'Payment declined'})
    except membership_service.MembershipError as e:
        return jsonify({'error': str(e)}), e.status


_QR_ALLOWED_MIME = {'image/png': 'png', 'image/jpeg': 'jpeg', 'image/webp': 'webp'}
_QR_MAX_UPLOAD_BYTES = 1_500_000


@api_bp.route('/library/payment-settings', methods=['GET'])
@api_login_required
def get_payment_settings():
    """Current fee / period / QR — prefills the onboarding step and settings."""
    from app.services import library_service
    return jsonify(library_service.get_payment_config())


@api_bp.route('/library/payment-settings', methods=['POST'])
@admin_required
def update_payment_settings():
    """Set the payment QR (uploaded image) and/or membership fee & period.
    Accepts multipart (field `qr` = image file, `fee`, `period`) so the same
    endpoint serves first-run onboarding and later edits."""
    from app.services import library_service
    qr_data_uri = None
    file = request.files.get('qr')
    if file and file.filename:
        mime = (file.mimetype or '').lower()
        if mime not in _QR_ALLOWED_MIME:
            return jsonify({'error': 'Please upload a PNG, JPG or WebP image'}), 400
        raw = file.read()
        if len(raw) > _QR_MAX_UPLOAD_BYTES:
            return jsonify({'error': 'Image too large — keep it under 1.5 MB'}), 400
        qr_data_uri = f'data:{mime};base64,' + base64.b64encode(raw).decode('ascii')

    fee = request.form.get('fee')
    period = request.form.get('period') or request.form.get('period_days')
    try:
        cfg = library_service.update_payment_settings(
            qr_data_uri=qr_data_uri,
            fee=fee if fee not in (None, '') else None,
            period_days=period if period not in (None, '') else None,
        )
    except library_service.SetupError as e:
        return jsonify({'error': str(e)}), e.status
    user_repository.log_action(_uid(), 'UPDATE_PAYMENT_SETTINGS', 'library', None,
                               f"fee={cfg['fee']} period={cfg['period_days']} qr={'set' if cfg['payment_qr'] else 'unset'}")
    return jsonify(cfg)


# ── Email reminder settings (library's own mailbox) ─────────────────────────

@api_bp.route('/library/email-settings', methods=['GET'])
@api_login_required
def get_email_settings():
    """Non-secret email config — prefills the onboarding step and Settings."""
    from app.services import smtp_config_service
    return jsonify(smtp_config_service.get_email_config())


@api_bp.route('/library/email-settings', methods=['POST'])
@admin_required
def update_email_settings():
    """Save the library's sending mailbox. Sends a test email first and only
    enables reminders if it succeeds (action='save', default), or turns
    reminders off (action='disable'). Used by onboarding and Settings alike."""
    from app.services import smtp_config_service
    data = request.get_json() or {}
    action = (data.get('action') or 'save').lower()
    try:
        if action == 'disable':
            cfg = smtp_config_service.disable_email_config()
            user_repository.log_action(_uid(), 'UPDATE_EMAIL_SETTINGS', 'library', None,
                                       'Email reminders disabled')
            return jsonify(cfg)
        cfg = smtp_config_service.save_email_config(
            provider=data.get('provider'),
            email=data.get('email'),
            app_password=data.get('app_password'),
        )
    except smtp_config_service.SmtpConfigError as e:
        return jsonify({'error': str(e)}), e.status
    user_repository.log_action(_uid(), 'UPDATE_EMAIL_SETTINGS', 'library', None,
                               f"Email reminders enabled via {cfg['provider']} ({cfg['email']})")
    return jsonify(cfg)


@api_bp.route('/members', methods=['POST'])
@api_login_required
def add_member():
    data = request.get_json() or {}
    err = require_fields(data, 'first_name', 'last_name', 'phone')
    if err:
        return err
    try:
        code = member_service.add_member(data)
        user_repository.log_action(
            _uid(), 'ADD_MEMBER', 'member', None,
            f"Enrolled {data['first_name']} {data['last_name']} as {code}"
        )
        return jsonify({'member_code': code, 'message': 'Member enrolled'}), 201
    except ValueError as e:
        return jsonify({'error': str(e)}), 400


@api_bp.route('/members/<int:member_id>')
@api_login_required
def get_member(member_id):
    m = member_repository.get_member_by_id(member_id)
    if not m:
        return jsonify({'error': 'Member not found'}), 404
    return jsonify(dict(m))


@api_bp.route('/members/<int:member_id>', methods=['PUT'])
@api_login_required
def update_member(member_id):
    data = request.get_json() or {}
    m = member_repository.get_member_by_id(member_id)
    if not m:
        return jsonify({'error': 'Member not found'}), 404
    db = get_db()
    phone = (data.get('phone', m['phone']) or '').strip() or None
    # Normalise email to NULL when blank so it doesn't collide on the UNIQUE index.
    email = (data.get('email', m['email']) or '').strip() or None
    if email:
        clash = db.execute(
            'SELECT id FROM members WHERE email = ? AND id != ?', (email, member_id)
        ).fetchone()
        if clash:
            return jsonify({'error': f"Another member already uses the email '{email}'"}), 400
    db.execute(
        'UPDATE members SET phone = ?, email = ? WHERE id = ?',
        (phone, email, member_id)
    )
    db.commit()
    user_repository.log_action(_uid(), 'UPDATE_MEMBER', 'member', member_id)
    return jsonify({'message': 'Member updated'})


@api_bp.route('/members/<int:member_id>/suspend', methods=['POST'])
@api_login_required
def suspend_member(member_id):
    m = member_repository.get_member_by_id(member_id)
    if not m:
        return jsonify({'error': 'Member not found'}), 404
    db = get_db()
    db.execute("UPDATE members SET status = 'Suspended' WHERE id = ?", (member_id,))
    db.commit()
    user_repository.log_action(_uid(), 'SUSPEND_MEMBER', 'member', member_id)
    return jsonify({'message': 'Member suspended'})


@api_bp.route('/members/<int:member_id>/reinstate', methods=['POST'])
@api_login_required
def reinstate_member(member_id):
    m = member_repository.get_member_by_id(member_id)
    if not m:
        return jsonify({'error': 'Member not found'}), 404
    db = get_db()
    # Clear the automation flag too, so a manual reinstatement isn't treated as
    # an auto-suspension that the escalation agent would later reverse or re-log.
    db.execute(
        "UPDATE members SET status = 'Active', auto_suspended = 0 WHERE id = ?",
        (member_id,)
    )
    db.commit()
    user_repository.log_action(_uid(), 'REINSTATE_MEMBER', 'member', member_id)
    return jsonify({'message': 'Member reinstated'})


@api_bp.route('/members/<int:member_id>/renew', methods=['POST'])
@api_login_required
def renew_membership(member_id):
    m = member_repository.get_member_by_id(member_id)
    if not m:
        return jsonify({'error': 'Member not found'}), 404

    current_expiry = m['membership_expiry']
    if isinstance(current_expiry, str):
        current_expiry = date.fromisoformat(current_expiry)

    # Renew from today if expired, or extend from current expiry
    base = max(date.today(), current_expiry)
    new_expiry = base + timedelta(days=365)

    db = get_db()
    db.execute(
        "UPDATE members SET membership_expiry = ?, status = 'Active' WHERE id = ?",
        (new_expiry.isoformat(), member_id)
    )
    db.commit()
    user_repository.log_action(
        _uid(), 'RENEW_MEMBERSHIP', 'member', member_id,
        f"New expiry: {new_expiry.isoformat()}"
    )
    return jsonify({'message': 'Membership renewed', 'new_expiry': new_expiry.isoformat()})


@api_bp.route('/members/<int:member_id>/history')
@api_login_required
def get_member_history(member_id):
    history = member_repository.get_member_history(member_id)
    return jsonify([dict(h) for h in history])


@api_bp.route('/members/<int:member_id>/fines')
@api_login_required
def get_member_fines(member_id):
    fines = circulation_repository.get_member_fines(member_id)
    return jsonify([dict(f) for f in fines])


# ── Reservations ────────────────────────────────────────────────

@api_bp.route('/reservations')
@api_login_required
def get_reservations():
    """Every outstanding reservation across the library (admin overview)."""
    rows = reservation_service.get_all_active_reservations()
    return jsonify([dict(r) for r in rows])


@api_bp.route('/books/<int:book_id>/reservations')
@api_login_required
def get_book_reservations(book_id):
    """Ordered reservation queue for a single title."""
    rows = reservation_service.get_book_queue(book_id)
    return jsonify([dict(r) for r in rows])


@api_bp.route('/members/<int:member_id>/reserve', methods=['POST'])
@api_login_required
def reserve_for_member(member_id):
    """Admin places a reservation on behalf of a member."""
    data = request.get_json() or {}
    err = require_fields(data, 'book_id')
    if err:
        return err
    try:
        result = reservation_service.reserve(data['book_id'], member_id)
        user_repository.log_action(
            _uid(), 'RESERVE_BOOK', 'book', data['book_id'],
            f"Member ID: {member_id}, queue position {result['position']}"
        )
        return jsonify(result), 201
    except ValueError as e:
        return jsonify({'error': str(e)}), 400


@api_bp.route('/reservations/<int:reservation_id>/cancel', methods=['POST'])
@api_login_required
def cancel_reservation(reservation_id):
    try:
        result = reservation_service.cancel(reservation_id)
        user_repository.log_action(_uid(), 'CANCEL_RESERVATION', 'reservation', reservation_id)
        return jsonify(result)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400


# ── Books (write) ────────────────────────────────────────────────

@api_bp.route('/books', methods=['POST'])
@api_login_required
def add_book():
    data = request.get_json() or {}
    err = require_fields(data, 'isbn', 'title', 'author')
    if err:
        return err
    try:
        book_repository.add_book(
            isbn=data['isbn'].strip(),
            title=data['title'].strip(),
            author=data['author'].strip(),
            publisher_id=data.get('publisher_id'),
            category_id=data.get('category_id'),
            edition=data.get('edition', '')
        )
        user_repository.log_action(
            _uid(), 'ADD_BOOK', 'book', None,
            f"ISBN: {data['isbn']}, Title: {data['title']}"
        )
        return jsonify({'message': 'Book inscribed in the registry'}), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 400


@api_bp.route('/books/<int:book_id>/copies', methods=['POST'])
@api_login_required
def add_copy(book_id):
    data = request.get_json() or {}
    condition = data.get('condition', 'Good')
    err = validate_enum(condition, {'Good', 'Fair', 'Poor'}, 'condition')
    if err:
        return err
    try:
        book_repository.add_copy(
            book_id=book_id,
            condition=condition,
            location=data.get('location', '')
        )
        return jsonify({'message': 'Copy added to the shelf'}), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 400


# ── Circulation ─────────────────────────────────────────────────

@api_bp.route('/circulation/issue', methods=['POST'])
@api_login_required
def issue_book():
    data = request.get_json() or {}
    err = require_fields(data, 'copy_id', 'member_id')
    if err:
        return err
    override = bool(data.get('override', False))
    try:
        circulation_service.issue_book(
            copy_id=data['copy_id'],
            member_id=data['member_id'],
            issued_by=_uid(),
            allow_override=override
        )
        user_repository.log_action(
            _uid(), 'ISSUE_BOOK', 'copy', data['copy_id'],
            f"Member ID: {data['member_id']}" + (", reservation override" if override else "")
        )
        return jsonify({'message': 'Book issued successfully'})
    except ReservationHold as e:
        # Held for another reserver — surface a flag so staff can choose to override.
        return jsonify({'error': str(e), 'reservation_hold': True}), 409
    except ValueError as e:
        return jsonify({'error': str(e)}), 400


@api_bp.route('/circulation/return', methods=['POST'])
@api_login_required
def return_book():
    data = request.get_json() or {}
    err = require_fields(data, 'issue_id')
    if err:
        return err
    condition = data.get('condition', 'Good')
    err = validate_enum(condition, {'Good', 'Fair', 'Poor'}, 'condition')
    if err:
        return err
    fine_collected = bool(data.get('fine_collected', False))
    try:
        result = circulation_service.return_book(
            issue_id=data['issue_id'],
            condition_at_return=condition,
            processed_by=_uid(),
            notes=data.get('notes', ''),
            fine_collected=fine_collected
        )
        user_repository.log_action(
            _uid(), 'RETURN_BOOK', 'issue', data['issue_id'],
            f"Condition: {condition}, Fine: {result['total_fine']}, Collected: {fine_collected}"
        )
        return jsonify({'message': 'Book returned to the shelf', **result})
    except OverdueFineRequired as e:
        return jsonify({
            'fine_required': True,
            'error': str(e),
            'overdue_fine': e.overdue_fine,
            'damage_fine': e.damage_fine,
            'total_fine': e.total_fine,
            'days_overdue': e.days_overdue,
            'due_date': e.due_date,
            'prior_fines': e.prior_fines,
            'prior_total': e.prior_total,
            'grand_total': e.grand_total,
            'waiver_applied': e.waiver_applied,
        }), 402
    except ValueError as e:
        return jsonify({'error': str(e)}), 400


@api_bp.route('/circulation/renew/<int:issue_id>/eligibility')
@api_login_required
def renew_eligibility(issue_id):
    override = request.args.get('override') in ('1', 'true', 'True')
    verdict = circulation_service.check_renewal_eligibility(issue_id, allow_override=override)
    return jsonify(verdict)


@api_bp.route('/circulation/renew', methods=['POST'])
@api_login_required
def renew_book_route():
    data = request.get_json() or {}
    err = require_fields(data, 'issue_id')
    if err:
        return err
    override = bool(data.get('override', False))
    try:
        result = circulation_service.renew_book(data['issue_id'], allow_override=override)
        user_repository.log_action(
            _uid(), 'RENEW_BOOK', 'issue', data['issue_id'],
            f"New due: {result['new_due_date']}, "
            f"renewal {result['renewals_used']}/{result['max_renewals']}"
            + (", staff override" if override else "")
        )
        return jsonify(result)
    except RenewalNotAllowed as e:
        return jsonify({'error': str(e), 'reason': e.reason}), 400


@api_bp.route('/circulation/fines')
@api_login_required
def get_fines():
    status = request.args.get('status', 'Unpaid')  # Unpaid | Paid | All
    db = get_db()
    allowed = {'Unpaid', 'Paid', 'All'}
    if status not in allowed:
        status = 'All'
    where = '' if status == 'All' else 'AND f.status = ?'
    params = () if status == 'All' else (status,)
    fines = db.execute(f'''
        SELECT f.id, f.amount, f.waived, ROUND(f.amount - f.waived, 2) AS payable,
               f.fine_type, f.status, f.paid_date,
               m.first_name, m.last_name, m.member_code,
               b.title, bi.issue_date, bi.due_date, br.return_date
        FROM fines f
        JOIN members m ON f.member_id = m.id
        JOIN book_returns br ON f.return_id = br.id
        JOIN book_issues bi ON br.issue_id = bi.id
        JOIN copies c ON bi.copy_id = c.id
        JOIN books b ON c.book_id = b.id
        WHERE 1=1 {where}
        ORDER BY br.return_date DESC
    ''', params).fetchall()
    result = [dict(f) for f in fines]

    # Books still on loan and past due have no fine row yet (fines are only
    # written on return), so every overdue member would be missing from the
    # Unpaid list. Surface each active overdue loan as a synthetic, accruing
    # Unpaid fine so staff can see who currently owes. These are computed live
    # — not stored — and crystallise into a real fine row when the book is
    # returned, so they carry no DB id and can't be "collected" until then.
    if status in ('Unpaid', 'All'):
        fine_per_day = circulation_service._get_setting('fine_per_day', 5.0)
        overdue = db.execute('''
            SELECT bi.id AS issue_id, bi.issue_date, bi.due_date,
                   CAST(julianday('now') - julianday(bi.due_date) AS INTEGER) AS days_overdue,
                   m.first_name, m.last_name, m.member_code,
                   b.title
            FROM book_issues bi
            JOIN members m ON bi.member_id = m.id
            JOIN copies c ON bi.copy_id = c.id
            JOIN books b ON c.book_id = b.id
            WHERE bi.status = 'Active' AND bi.due_date < date('now')
            ORDER BY bi.due_date ASC
        ''').fetchall()
        for o in overdue:
            days = max(0, o['days_overdue'])
            amount = round(days * fine_per_day, 2)
            result.append({
                'id': None,
                'issue_id': o['issue_id'],
                'accruing': True,
                'amount': amount,
                'waived': 0,
                'payable': amount,
                'fine_type': 'Overdue',
                'status': 'Unpaid',
                'paid_date': None,
                'first_name': o['first_name'],
                'last_name': o['last_name'],
                'member_code': o['member_code'],
                'title': o['title'],
                'issue_date': o['issue_date'],
                'due_date': o['due_date'],
                'return_date': None,
                'days_overdue': days,
            })

    return jsonify(result)


@api_bp.route('/circulation/fines/<int:fine_id>/pay', methods=['POST'])
@api_login_required
def pay_fine(fine_id):
    db = get_db()
    fine = db.execute('SELECT * FROM fines WHERE id = ?', (fine_id,)).fetchone()
    if not fine:
        return jsonify({'error': 'Fine not found'}), 404
    if fine['status'] == 'Paid':
        return jsonify({'error': 'Fine already paid'}), 400
    circulation_repository.mark_fine_paid(fine_id, _uid())
    user_repository.log_action(_uid(), 'PAY_FINE', 'fine', fine_id)
    return jsonify({'message': 'Fine settled'})


@api_bp.route('/reminders/send-overdue', methods=['POST'])
@admin_required
def send_overdue_reminders():
    """Manual 'Send reminders now' — email every member with an overdue loan a
    one-time overdue notice (deduped per overdue episode)."""
    summary = reminder_service.send_overdue_notices()
    user_repository.log_action(
        _uid(), 'SEND_OVERDUE_REMINDERS', None, None,
        f"Overdue notices: {summary['sent']} sent, {summary['failed']} failed "
        f"({summary['candidates']} due)"
    )
    return jsonify(summary)


@api_bp.route('/circulation/active')
@api_login_required
def get_active_issues():
    member_id = request.args.get('member_id')
    db = get_db()
    if member_id:
        issues = db.execute('''
            SELECT bi.id, bi.issue_date, bi.due_date, bi.renewal_count,
                   m.first_name, m.last_name, m.member_code,
                   b.title, c.id as copy_id,
                   CASE WHEN bi.due_date < date('now') THEN 1 ELSE 0 END as is_overdue
            FROM book_issues bi
            JOIN members m ON bi.member_id = m.id
            JOIN copies c ON bi.copy_id = c.id
            JOIN books b ON c.book_id = b.id
            WHERE bi.status = 'Active' AND bi.member_id = ?
            ORDER BY bi.due_date ASC
        ''', (member_id,)).fetchall()
    else:
        issues = db.execute('''
            SELECT bi.id, bi.issue_date, bi.due_date, bi.renewal_count,
                   m.first_name, m.last_name, m.member_code,
                   b.title, c.id as copy_id,
                   CASE WHEN bi.due_date < date('now') THEN 1 ELSE 0 END as is_overdue
            FROM book_issues bi
            JOIN members m ON bi.member_id = m.id
            JOIN copies c ON bi.copy_id = c.id
            JOIN books b ON c.book_id = b.id
            WHERE bi.status = 'Active'
            ORDER BY bi.due_date ASC
        ''').fetchall()
    return jsonify([dict(i) for i in issues])


@api_bp.route('/circulation/returns')
@api_login_required
def get_recent_returns():
    """Past returns, newest first — the history of books coming back to the
    shelf, with who returned it, when, its condition and any fine charged."""
    member_id = request.args.get('member_id')
    limit = min(int(request.args.get('limit', 100)), 500)
    db = get_db()
    params = []
    where = ''
    if member_id:
        where = 'WHERE bi.member_id = ?'
        params.append(member_id)
    params.append(limit)
    rows = db.execute(f'''
        SELECT br.id, br.return_date, br.condition_at_return, br.notes,
               bi.issue_date, bi.due_date,
               m.first_name, m.last_name, m.member_code,
               b.title, b.author,
               CASE WHEN br.return_date > bi.due_date THEN 1 ELSE 0 END as was_late,
               COALESCE(SUM(f.amount), 0) as fine_amount,
               COALESCE(SUM(CASE WHEN f.status='Unpaid' THEN f.amount ELSE 0 END), 0) as fine_unpaid
        FROM book_returns br
        JOIN book_issues bi ON br.issue_id = bi.id
        JOIN members m ON bi.member_id = m.id
        JOIN copies c ON bi.copy_id = c.id
        JOIN books b ON c.book_id = b.id
        LEFT JOIN fines f ON f.return_id = br.id
        {where}
        GROUP BY br.id
        ORDER BY br.return_date DESC, br.id DESC
        LIMIT ?
    ''', params).fetchall()
    return jsonify([dict(r) for r in rows])


# ── Acquisition ─────────────────────────────────────────────────

@api_bp.route('/acquisition/donate', methods=['POST'])
@api_login_required
def donate():
    data = request.get_json() or {}
    err = require_fields(data, 'donor_name')
    if err:
        return err
    try:
        acquisition_service.donate_book(form_data=data, received_by=_uid())
        user_repository.log_action(
            _uid(), 'DONATE_BOOK', details=f"Donor: {data['donor_name']}"
        )
        return jsonify({'message': 'Donation recorded in the annals'})
    except Exception as e:
        return jsonify({'error': str(e)}), 400


@api_bp.route('/acquisition/purchase', methods=['POST'])
@api_login_required
def purchase():
    data = request.get_json() or {}
    err = require_fields(data, 'book_id', 'vendor_name')
    if err:
        return err
    try:
        acquisition_service.purchase_book(
            book_id=data['book_id'],
            vendor_name=data['vendor_name'],
            cost=data.get('cost', 0),
            invoice_number=data.get('invoice_number', ''),
            purchased_by=_uid(),
            condition=data.get('condition', 'Good'),
            location=data.get('location', '')
        )
        user_repository.log_action(
            _uid(), 'PURCHASE_BOOK', 'book', data['book_id'],
            f"Vendor: {data['vendor_name']}, Cost: {data.get('cost', 0)}"
        )
        return jsonify({'message': 'Purchase recorded'})
    except Exception as e:
        return jsonify({'error': str(e)}), 400


@api_bp.route('/acquisition/discard', methods=['POST'])
@admin_required
def discard():
    data = request.get_json() or {}
    err = require_fields(data, 'book_id', 'reason')
    if err:
        return err
    try:
        acquisition_service.discard_book(
            book_id=data['book_id'],
            reason=data['reason'],
            authorised_by=_uid(),
            notes=data.get('notes', '')
        )
        user_repository.log_action(
            _uid(), 'DISCARD_BOOK', 'book', data['book_id'],
            f"Reason: {data['reason']}"
        )
        return jsonify({'message': 'One copy removed from the collection'})
    except Exception as e:
        return jsonify({'error': str(e)}), 400


@api_bp.route('/acquisition/donations')
@api_login_required
def get_donations():
    donations = acquisition_service.get_all_donations()
    return jsonify([dict(d) for d in donations])


@api_bp.route('/acquisition/purchases')
@api_login_required
def get_purchases():
    purchases = acquisition_service.get_all_purchases()
    return jsonify([dict(p) for p in purchases])


@api_bp.route('/acquisition/discards')
@api_login_required
def get_discards():
    discards = acquisition_service.get_all_discards()
    return jsonify([dict(d) for d in discards])
