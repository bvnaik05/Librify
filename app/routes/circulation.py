from flask import Blueprint, render_template, request, redirect, url_for
from app.services import circulation_service, book_service, member_service
from app.repositories import circulation_repository

circ_bp = Blueprint('circulation', __name__, url_prefix='/circulation')

@circ_bp.route('/issue', methods=['GET', 'POST'])
def issue_book():
    if request.method == 'POST':
        circulation_service.issue_book(
            copy_id=request.form['copy_id'],
            member_id=request.form['member_id']
        )
        return redirect(url_for('circulation.issue_book'))
    books = book_service.get_all_books()
    members = member_service.get_all_members()
    return render_template('circulation/issue.html', 
                           books=books, members=members)

@circ_bp.route('/return', methods=['GET', 'POST'])
def return_book():
    fine = None
    if request.method == 'POST':
        fine = circulation_service.return_book(
            issue_id=request.form['issue_id'],
            condition_at_return=request.form['condition']
        )
        return render_template('circulation/return.html', fine=fine)
    return render_template('circulation/return.html', fine=None)