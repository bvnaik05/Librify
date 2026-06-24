from flask import Blueprint, render_template, request, redirect, url_for
from app.services import book_service
from app.utils import login_required

books_bp = Blueprint('books', __name__, url_prefix='/books')

@books_bp.route('/')
@login_required
def list_books():
    books = book_service.get_all_books()
    return render_template('books/list.html', books=books)

@books_bp.route('/add', methods=['GET', 'POST'])
@login_required
def add_book():
    error = None
    if request.method == 'POST':
        try:
            book_service.add_book(request.form)
            return redirect(url_for('books.list_books'))
        except ValueError as e:
            error = str(e)
    return render_template('books/add.html', error=error)

@books_bp.route('/search')
@login_required
def search():
    query = request.args.get('q', '')
    results = book_service.search_books(query)
    return render_template('books/search.html',
                           results=results, query=query)

@books_bp.route('/<int:book_id>/copies', methods=['GET', 'POST'])
@login_required
def manage_copies(book_id):
    error = None
    if request.method == 'POST':
        try:
            book_service.add_copy(
                book_id=book_id,
                condition=request.form['condition'],
                location=request.form['location']
            )
            return redirect(url_for('books.manage_copies', 
                                    book_id=book_id))
        except Exception as e:
            error = str(e)
    copies = book_service.get_copies_for_book(book_id)
    return render_template('books/copies.html',
                           copies=copies, book_id=book_id, error=error)