from flask import Blueprint, jsonify, session, request
from app.repositories import book_repository, member_repository
from app.repositories import circulation_repository, user_repository
from app.services import circulation_service, member_service, acquisition_service
from app.services.circulation_service import OverdueFineRequired
from app.database import get_db
from app.utils import api_login_required, admin_required, require_fields, validate_enum
from datetime import date, timedelta
import urllib.request
import json as _json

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
    # Pick first subject that looks like a genre (short, capitalised)
    genre = next((s for s in subjects if len(s) < 40), subjects[0] if subjects else '')

    result = {
        'exists': False,
        'isbn': isbn,
        'title': doc.get('title', ''),
        'author': ', '.join(doc.get('author_name', [])),
        'publisher': (doc.get('publisher') or [''])[0],
        'year': doc.get('first_publish_year'),
        'subject': genre,
        'cover_url': f'https://covers.openlibrary.org/b/isbn/{isbn}-M.jpg',
    }
    return jsonify(result)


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
def search_books():
    query = request.args.get('q', '').strip()
    if not query:
        return jsonify({'error': 'Search query is required'}), 400
    results = book_repository.search_books(query)
    return jsonify([dict(b) for b in results])


@api_bp.route('/books/<int:book_id>/copies')
def get_copies(book_id):
    copies = book_repository.get_copies_for_book(book_id)
    return jsonify([dict(c) for c in copies])


@api_bp.route('/categories')
def get_categories():
    db = get_db()
    categories = db.execute('SELECT * FROM categories ORDER BY name').fetchall()
    return jsonify([dict(c) for c in categories])


@api_bp.route('/session')
def get_session():
    # Auth bypassed — always report a dummy admin session
    return jsonify({
        'logged_in': True,
        'user_id': 0,
        'username': 'admin',
        'role': 'admin',
        'full_name': 'Admin'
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
        "SELECT COALESCE(SUM(amount), 0) as total, COUNT(*) as count FROM fines WHERE status = 'Unpaid'"
    ).fetchone()
    total_members = db.execute(
        "SELECT COUNT(*) as count FROM members WHERE status = 'Active'"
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
        'active_members': total_members
    })


@api_bp.route('/overdue')
@api_login_required
def get_overdue():
    db = get_db()
    overdue = db.execute('''
        SELECT bi.id, bi.due_date, bi.issue_date,
               m.first_name, m.last_name, m.member_code, m.phone,
               b.title, b.isbn,
               (julianday('now') - julianday(bi.due_date)) as days_overdue
        FROM book_issues bi
        JOIN members m ON bi.member_id = m.id
        JOIN copies c ON bi.copy_id = c.id
        JOIN books b ON c.book_id = b.id
        WHERE bi.status = 'Active' AND bi.due_date < date('now')
        ORDER BY bi.due_date ASC
    ''').fetchall()
    return jsonify([dict(o) for o in overdue])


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
    phone = data.get('phone', m['phone'])
    email = data.get('email', m['email'])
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
    db.execute("UPDATE members SET status = 'Active' WHERE id = ?", (member_id,))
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


@api_bp.route('/members/<int:member_id>/waitlist', methods=['POST'])
@api_login_required
def join_waitlist(member_id):
    data = request.get_json() or {}
    err = require_fields(data, 'book_id')
    if err:
        return err
    try:
        member_repository.add_to_waitlist(data['book_id'], member_id)
        return jsonify({'message': 'Added to waitlist'})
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
    try:
        circulation_service.issue_book(
            copy_id=data['copy_id'],
            member_id=data['member_id'],
            issued_by=_uid()
        )
        user_repository.log_action(
            _uid(), 'ISSUE_BOOK', 'copy', data['copy_id'],
            f"Member ID: {data['member_id']}"
        )
        return jsonify({'message': 'Book issued successfully'})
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
        }), 402
    except ValueError as e:
        return jsonify({'error': str(e)}), 400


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
        SELECT f.id, f.amount, f.fine_type, f.status, f.paid_date,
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
    return jsonify([dict(f) for f in fines])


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


@api_bp.route('/circulation/active')
@api_login_required
def get_active_issues():
    member_id = request.args.get('member_id')
    db = get_db()
    if member_id:
        issues = db.execute('''
            SELECT bi.id, bi.issue_date, bi.due_date,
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
            SELECT bi.id, bi.issue_date, bi.due_date,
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
