from app.repositories import acquisition_repository, book_repository
from app.database import get_db
from datetime import date

def donate_book(book_id, donor_name, donor_phone,
                received_by, condition='Good', 
                location='', notes=''):
    if not donor_name:
        raise ValueError("Donor name is required")
    
    # Add the physical copy first
    book_repository.add_copy(book_id, condition, location)
    
    # Get the copy id that was just created
    db = get_db()
    copy = db.execute(
        'SELECT id FROM copies WHERE book_id = ? ORDER BY id DESC LIMIT 1',
        (book_id,)
    ).fetchone()
    
    acquisition_repository.record_donation(
        copy_id=copy['id'],
        donor_name=donor_name,
        donor_phone=donor_phone,
        donation_date=date.today().isoformat(),
        received_by=received_by,
        notes=notes
    )

def purchase_book(book_id, vendor_name, cost, invoice_number,
                  purchased_by, condition='Good', location=''):
    if not vendor_name or not cost:
        raise ValueError("Vendor name and cost are required")
    
    book_repository.add_copy(book_id, condition, location)
    
    db = get_db()
    copy = db.execute(
        'SELECT id FROM copies WHERE book_id = ? ORDER BY id DESC LIMIT 1',
        (book_id,)
    ).fetchone()
    
    acquisition_repository.record_purchase(
        copy_id=copy['id'],
        vendor_name=vendor_name,
        cost=float(cost),
        purchase_date=date.today().isoformat(),
        purchased_by=purchased_by,
        invoice_number=invoice_number
    )

def discard_copy(copy_id, reason, authorised_by, notes=''):
    if not reason:
        raise ValueError("Reason for discard is required")
    acquisition_repository.record_discard(
        copy_id=copy_id,
        reason=reason,
        discard_date=date.today().isoformat(),
        authorised_by=authorised_by,
        notes=notes
    )

def get_all_donations():
    return acquisition_repository.get_all_donations()

def get_all_purchases():
    return acquisition_repository.get_all_purchases()

def get_all_discards():
    return acquisition_repository.get_all_discards()
