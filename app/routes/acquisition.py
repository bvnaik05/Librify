from flask import Blueprint, render_template, request, redirect, url_for, session
from app.services import acquisition_service, book_service
from app.utils import login_required

acquisition_bp = Blueprint('acquisition', __name__, url_prefix='/acquisition')

@acquisition_bp.route('/donate', methods=['GET', 'POST'])
@login_required
def donate():
    error = None
    if request.method == 'POST':
        try:
            acquisition_service.donate_book(
                book_id=request.form['book_id'],
                donor_name=request.form['donor_name'],
                donor_phone=request.form.get('donor_phone', ''),
                received_by=session['user_id'],
                condition=request.form.get('condition', 'Good'),
                location=request.form.get('location', ''),
                notes=request.form.get('notes', '')
            )
            return redirect(url_for('acquisition.donations_list'))
        except Exception as e:
            error = str(e)
    books = book_service.get_all_books()
    return render_template('acquisition/donate.html',
                           books=books, error=error)

@acquisition_bp.route('/purchase', methods=['GET', 'POST'])
@login_required
def purchase():
    error = None
    if request.method == 'POST':
        try:
            acquisition_service.purchase_book(
                book_id=request.form['book_id'],
                vendor_name=request.form['vendor_name'],
                cost=request.form['cost'],
                invoice_number=request.form.get('invoice_number', ''),
                purchased_by=session['user_id'],
                condition=request.form.get('condition', 'Good'),
                location=request.form.get('location', '')
            )
            return redirect(url_for('acquisition.purchases_list'))
        except Exception as e:
            error = str(e)
    books = book_service.get_all_books()
    return render_template('acquisition/purchase.html',
                           books=books, error=error)

@acquisition_bp.route('/discard', methods=['GET', 'POST'])
@login_required
def discard():
    error = None
    if request.method == 'POST':
        try:
            acquisition_service.discard_copy(
                copy_id=request.form['copy_id'],
                reason=request.form['reason'],
                authorised_by=session['user_id'],
                notes=request.form.get('notes', '')
            )
            return redirect(url_for('acquisition.discards_list'))
        except Exception as e:
            error = str(e)
    return render_template('acquisition/discard.html', error=error)

@acquisition_bp.route('/donations')
@login_required
def donations_list():
    donations = acquisition_service.get_all_donations()
    return render_template('acquisition/donations_list.html',
                           donations=donations)

@acquisition_bp.route('/purchases')
@login_required
def purchases_list():
    purchases = acquisition_service.get_all_purchases()
    return render_template('acquisition/purchases_list.html',
                           purchases=purchases)

@acquisition_bp.route('/discards')
@login_required
def discards_list():
    discards = acquisition_service.get_all_discards()
    return render_template('acquisition/discards_list.html',
                           discards=discards)
