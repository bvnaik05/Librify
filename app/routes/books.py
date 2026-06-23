from flask import Blueprint, render_template, request, redirect, url_for
from app.services import book_service

# Blueprint groups related routes together
books_bp = Blueprint('books', __name__, url_prefix='/books')

@books_bp.route('/')
def list_books():
    books = book_service.get_all_books()
    return render_template('books/list.html', books=books)

@books_bp.route('/add', methods=['GET', 'POST'])
def add_book():
    if request.method == 'POST':
        book_service.add_book(request.form)
        return redirect(url_for('books.list_books'))
    return render_template('books/add.html')