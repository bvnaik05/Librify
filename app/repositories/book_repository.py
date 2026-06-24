def add_copy(book_id, condition, location):
    db = get_db()
    db.execute('''
        INSERT INTO copies (book_id, condition, status, location)
        VALUES (?, ?, 'Available', ?)
    ''', (book_id, condition, location))
    db.execute('''
        UPDATE books 
        SET total_copies = total_copies + 1,
            available_copies = available_copies + 1
        WHERE id = ?
    ''', (book_id,))
    db.commit()

def get_copies_for_book(book_id):
    db = get_db()
    return db.execute('''
        SELECT * FROM copies WHERE book_id = ?
        ORDER BY id
    ''', (book_id,)).fetchall()