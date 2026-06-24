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

@circ_bp.route('/fines')
@login_required
def fines_list():
    from app.repositories import circulation_repository
    fines = circulation_repository.get_unpaid_fines()
    return render_template('circulation/fines.html', fines=fines)

@circ_bp.route('/fines/<int:fine_id>/pay', methods=['POST'])
@login_required
def pay_fine(fine_id):
    from app.repositories import circulation_repository
    circulation_repository.mark_fine_paid(fine_id, session['user_id'])
    return redirect(url_for('circulation.fines_list'))