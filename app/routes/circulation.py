from flask import Blueprint, render_template, request, redirect, url_for, session
from app.services import circulation_service, book_service, member_service
from app.utils import login_required

circ_bp = Blueprint('circulation', __name__, url_prefix='/circulation')

@circ_bp.route('/issue', methods=['GET', 'POST'])
@login_required
def issue_book():
    error = None
    if request.method == 'POST':
        try:
            circulation_service.issue_book(
                copy_id=request.form['copy_id'],
                member_id=request.form['member_id'],
                issued_by=session['user_id']
            )
            return redirect(url_for('circulation.issue_book'))
        except ValueError as e:
            error = str(e)
    books = book_service.get_all_books()
    members = member_service.get_all_members()
    return render_template('circulation/issue.html',
                           books=books, members=members, error=error)

@circ_bp.route('/return', methods=['GET', 'POST'])
@login_required
def return_book():
    fine = None
    error = None
    if request.method == 'POST':
        try:
            fine = circulation_service.return_book(
                issue_id=request.form['issue_id'],
                condition_at_return=request.form['condition'],
                processed_by=session['user_id']
            )
        except ValueError as e:
            error = str(e)
    return render_template('circulation/return.html',
                           fine=fine, error=error)