"""
Seed 50 Project Gutenberg books into librify.db using the Gutendex API.
Each book gets a random number of physical copies (1–5).
Safe to re-run: skips books already present by ISBN.
"""
import random
import sqlite3
import urllib.request
import json
import string

DB_PATH = 'librify.db'
GUTENDEX_URL = 'https://gutendex.com/books/?mime_type=text%2Fplain&page={page}'
TARGET = 50
SHELVES = ['A', 'B', 'C', 'D', 'E']


def fetch_page(page):
    url = GUTENDEX_URL.format(page=page)
    req = urllib.request.Request(url, headers={'User-Agent': 'Librify/1.0'})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())


def make_isbn(book_id):
    """Gutenberg books predate ISBNs — generate a stable fake one from the ID."""
    suffix = str(book_id).zfill(9)
    return f'978-0-{suffix[:3]}-{suffix[3:9]}-0'


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')

    # Ensure a default category exists
    existing_cat = conn.execute("SELECT id FROM categories WHERE name='Classic Literature'").fetchone()
    if existing_cat:
        cat_id = existing_cat['id']
    else:
        conn.execute("INSERT INTO categories (name) VALUES ('Classic Literature')")
        cat_id = conn.execute("SELECT last_insert_rowid() as id").fetchone()['id']
        conn.commit()

    books_added = 0
    copies_added = 0
    page = 1

    print(f'Fetching books from Gutendex…')

    while books_added < TARGET:
        try:
            data = fetch_page(page)
        except Exception as e:
            print(f'  Failed to fetch page {page}: {e}')
            break

        for item in data.get('results', []):
            if books_added >= TARGET:
                break

            title = item.get('title', '').strip()
            if not title:
                continue

            authors = item.get('authors', [])
            author = authors[0]['name'] if authors else 'Unknown'
            # Gutenberg format is "Last, First" — flip it
            if ',' in author:
                parts = author.split(',', 1)
                author = parts[1].strip() + ' ' + parts[0].strip()

            book_id = item.get('id', 0)
            isbn = make_isbn(book_id)

            # Skip if already in DB
            if conn.execute('SELECT id FROM books WHERE isbn = ?', (isbn,)).fetchone():
                continue

            # Insert book
            conn.execute('''
                INSERT INTO books (isbn, title, author, category_id, edition,
                                   total_copies, available_copies)
                VALUES (?, ?, ?, ?, '', 0, 0)
            ''', (isbn, title, author, cat_id))
            db_book_id = conn.execute('SELECT last_insert_rowid() as id').fetchone()['id']

            # Random 1–5 copies
            num_copies = random.randint(1, 5)
            shelf = random.choice(SHELVES)
            shelf_num = random.randint(1, 20)
            location = f'Shelf {shelf}-{shelf_num}'
            condition = random.choices(['Good', 'Fair', 'Poor'], weights=[70, 20, 10])[0]

            for _ in range(num_copies):
                conn.execute('''
                    INSERT INTO copies (book_id, condition, status, location)
                    VALUES (?, ?, 'Available', ?)
                ''', (db_book_id, condition, location))

            conn.execute('''
                UPDATE books SET total_copies = ?, available_copies = ? WHERE id = ?
            ''', (num_copies, num_copies, db_book_id))

            books_added += 1
            copies_added += num_copies
            print(f'  [{books_added:2d}/50] {title[:55]:<55} {num_copies} cop{"y" if num_copies==1 else "ies"}')

        if not data.get('next'):
            print('No more pages from Gutendex.')
            break
        page += 1

    conn.commit()
    conn.close()

    print(f'\nDone. {books_added} books, {copies_added} total copies added.')


if __name__ == '__main__':
    main()
