from app.database import get_db

def get_all_books():
    db = get_db()
    books = db.execute('''
        SELECT b.id, b.isbn, b.title, b.author, b.edition,
               b.total_copies, b.available_copies,
               p.name as publisher_name,
               c.name as category_name
        FROM books b
        LEFT JOIN publishers p ON b.publisher_id = p.id
        LEFT JOIN categories c ON b.category_id = c.id
        ORDER BY b.title
    ''').fetchall()
    return books

def add_book(isbn, title, author, publisher_id, category_id, edition):
    db = get_db()
    db.execute('''
        INSERT INTO books (isbn, title, author, publisher_id, category_id, edition)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (isbn, title, author, publisher_id, category_id, edition))
    db.commit()

def search_books(query):
    db = get_db()
    search_term = f'%{query}%'
    return db.execute('''
        SELECT b.id, b.isbn, b.title, b.author,
               b.available_copies,
               p.name as publisher_name,
               c.name as category_name
        FROM books b
        LEFT JOIN publishers p ON b.publisher_id = p.id
        LEFT JOIN categories c ON b.category_id = c.id
        WHERE b.title LIKE ?
           OR b.author LIKE ?
           OR b.isbn LIKE ?
        ORDER BY b.title
    ''', (search_term, search_term, search_term)).fetchall()