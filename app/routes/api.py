from flask import Blueprint, jsonify, session
from app.repositories import book_repository, member_repository
from app.repositories import circulation_repository
from app.utils import login_required

api_bp = Blueprint('api', __name__, url_prefix='/api')

@api_bp.route('/books')
def get_books():
    books = book_repository.get_all_books()
    return jsonify([dict(b) for b in books])

@api_bp.route('/books/search')
def search_books():
    from flask import request
    from app.repositories import book_repository
    query = request.args.get('q', '')
    if not query:
        return jsonify([])
    results = book_repository.search_books(query)
    return jsonify([dict(b) for b in results])

@api_bp.route('/books/<int:book_id>/copies')
def get_copies(book_id):
    copies = book_repository.get_copies_for_book(book_id)
    return jsonify([dict(c) for c in copies])

@api_bp.route('/members')
@login_required
def get_members():
    members = member_repository.get_all_members()
    return jsonify([dict(m) for m in members])

@api_bp.route('/stats')
@login_required
def get_stats():
    from app.database import get_db
    db = get_db()

    total_books = db.execute(
        'SELECT COUNT(*) as count FROM books'
    ).fetchone()['count']

    total_copies = db.execute(
        'SELECT COUNT(*) as count FROM copies'
    ).fetchone()['count']

    available_copies = db.execute(
        "SELECT COUNT(*) as count FROM copies WHERE status = 'Available'"
    ).fetchone()['count']

    issued_copies = db.execute(
        "SELECT COUNT(*) as count FROM copies WHERE status = 'Issued'"
    ).fetchone()['count']

    overdue = db.execute('''
        SELECT COUNT(*) as count FROM book_issues
        WHERE status = 'Active' AND due_date < date('now')
    ''').fetchone()['count']

    unpaid_fines = db.execute('''
        SELECT COALESCE(SUM(amount), 0) as total 
        FROM fines WHERE status = 'Unpaid'
    ''').fetchone()['total']

    total_members = db.execute(
        "SELECT COUNT(*) as count FROM members WHERE status = 'Active'"
    ).fetchone()['count']

    return jsonify({
        'total_books': total_books,
        'total_copies': total_copies,
        'available_copies': available_copies,
        'issued_copies': issued_copies,
        'overdue_issues': overdue,
        'unpaid_fines_total': unpaid_fines,
        'active_members': total_members
    })

@api_bp.route('/overdue')
@login_required
def get_overdue():
    from app.database import get_db
    db = get_db()
    overdue = db.execute('''
        SELECT bi.id, bi.due_date, bi.issue_date,
               m.first_name, m.last_name, m.member_code, m.phone,
               b.title, b.isbn
        FROM book_issues bi
        JOIN members m ON bi.member_id = m.id
        JOIN copies c ON bi.copy_id = c.id
        JOIN books b ON c.book_id = b.id
        WHERE bi.status = 'Active' AND bi.due_date < date('now')
        ORDER BY bi.due_date ASC
    ''').fetchall()
    return jsonify([dict(o) for o in overdue])

@api_bp.route('/categories')
def get_categories():
    from app.database import get_db
    db = get_db()
    categories = db.execute(
        'SELECT * FROM categories ORDER BY name'
    ).fetchall()
    return jsonify([dict(c) for c in categories])
