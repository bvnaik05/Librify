from app.repositories import acquisition_repository, book_repository
from app.database import get_db
from datetime import date

def _sv(form_data, key):
    """Fetch a form value as a trimmed string. Tolerates callers that send
    numbers (e.g. book_id via JSON parseInt) instead of strings."""
    v = form_data.get(key, '')
    if v is None:
        return ''
    return str(v).strip()


def donate_book(form_data, received_by):
    donor_name = _sv(form_data, 'donor_name')
    if not donor_name:
        raise ValueError("Donor name is required")

    book_id = _sv(form_data, 'book_id')

    # Case 1 — existing book selected
    if book_id:
        final_book_id = int(book_id)

    # Case 2 — new book, must have isbn, title, author
    else:
        isbn = _sv(form_data, 'isbn')
        title = _sv(form_data, 'title')
        author = _sv(form_data, 'author')

        if not isbn or not title or not author:
            raise ValueError(
                "For a new book, ISBN, Title and Author are required"
            )

        # Check if ISBN already exists
        db = get_db()
        existing = db.execute(
            'SELECT id FROM books WHERE isbn = ?', (isbn,)
        ).fetchone()

        if existing:
            final_book_id = existing['id']
        else:
            book_repository.add_book(
                isbn=isbn,
                title=title,
                author=author,
                publisher_id=None,
                category_id=None,
                edition=_sv(form_data, 'edition')
            )
            db = get_db()
            new_book = db.execute(
                'SELECT id FROM books WHERE isbn = ?', (isbn,)
            ).fetchone()
            final_book_id = new_book['id']

    # Add physical copy
    condition = form_data.get('condition', 'Good') or 'Good'
    location = _sv(form_data, 'location')
    book_repository.add_copy(final_book_id, condition, location)

    # Get the copy just created
    db = get_db()
    copy = db.execute(
        'SELECT id FROM copies WHERE book_id = ? ORDER BY id DESC LIMIT 1',
        (final_book_id,)
    ).fetchone()

    # Record donation
    acquisition_repository.record_donation(
        copy_id=copy['id'],
        donor_name=donor_name,
        donor_phone=form_data.get('donor_phone', '').strip(),
        donation_date=date.today().isoformat(),
        received_by=received_by,
        notes=form_data.get('notes', '').strip()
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

def discard_book(book_id, reason, authorised_by, notes=''):
    if not book_id:
        raise ValueError("Book is required")
    if not reason:
        raise ValueError("Reason for discard is required")

    db = get_db()

    # Auto-select a copy to discard: prefer worst condition first
    copy = db.execute('''
        SELECT id FROM copies
        WHERE book_id = ? AND status = 'Available'
        ORDER BY CASE condition WHEN 'Poor' THEN 0 WHEN 'Fair' THEN 1 ELSE 2 END
        LIMIT 1
    ''', (book_id,)).fetchone()

    if not copy:
        raise ValueError("No available copies of this book to discard")

    acquisition_repository.record_discard(
        copy_id=copy['id'],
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

