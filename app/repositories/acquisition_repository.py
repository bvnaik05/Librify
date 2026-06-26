from app.database import get_db

def record_donation(copy_id, donor_name, donor_phone, 
                    donation_date, received_by, notes=''):
    db = get_db()
    db.execute('''
        INSERT INTO book_donations 
        (copy_id, donor_name, donor_phone, 
         donation_date, received_by, notes)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (copy_id, donor_name, donor_phone, 
          donation_date, received_by, notes))
    db.commit()

def record_purchase(copy_id, vendor_name, cost, purchase_date,
                    purchased_by, invoice_number=''):
    db = get_db()
    db.execute('''
        INSERT INTO book_purchases
        (copy_id, vendor_name, cost, purchase_date, 
         purchased_by, invoice_number)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (copy_id, vendor_name, cost, purchase_date,
          purchased_by, invoice_number))
    db.commit()

def record_discard(copy_id, reason, discard_date, 
                   authorised_by, notes=''):
    db = get_db()
    db.execute('''
        INSERT INTO book_discards
        (copy_id, reason, discard_date, authorised_by, notes)
        VALUES (?, ?, ?, ?, ?)
    ''', (copy_id, reason, discard_date, authorised_by, notes))
    # Copy exits the system
    db.execute(
        "UPDATE copies SET status = 'Discarded' WHERE id = ?",
        (copy_id,)
    )
    # Decrement available count
    db.execute('''
        UPDATE books 
        SET total_copies = total_copies - 1,
            available_copies = available_copies - 1
        WHERE id = (SELECT book_id FROM copies WHERE id = ?)
    ''', (copy_id,))
    db.commit()

def get_all_donations():
    db = get_db()
    return db.execute('''
        SELECT bd.*, b.title, b.isbn
        FROM book_donations bd
        JOIN copies c ON bd.copy_id = c.id
        JOIN books b ON c.book_id = b.id
        ORDER BY bd.donation_date DESC
    ''').fetchall()

def get_all_purchases():
    db = get_db()
    return db.execute('''
        SELECT bp.*, b.title, b.isbn
        FROM book_purchases bp
        JOIN copies c ON bp.copy_id = c.id
        JOIN books b ON c.book_id = b.id
        ORDER BY bp.purchase_date DESC
    ''').fetchall()

def get_all_discards():
    db = get_db()
    return db.execute('''
        SELECT bd.id, bd.discard_date, bd.reason, bd.notes,
               b.title, b.author, b.isbn,
               b.total_copies, b.available_copies
        FROM book_discards bd
        JOIN copies c ON bd.copy_id = c.id
        JOIN books b ON c.book_id = b.id
        ORDER BY bd.discard_date DESC
    ''').fetchall()
