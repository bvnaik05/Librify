"""
Import books from Open Library — the single source for catalogue data & covers.

What it does (idempotent, additive):
  1. For a spread of genres, pulls popular books from Open Library's search API,
     keeping only those that carry a cover id (so their covers render reliably)
     and an author.
  2. Inserts each as a book (+ physical copies) under the matching category,
     storing its Open Library cover_id.
  3. Backfills cover_id on any pre-existing books that don't have one yet, by
     looking them up on Open Library by ISBN.

Requires internet access. Run on the machine that hosts the app:
    python migrate_add_cover_id.py     # once, adds the cover_id column
    python import_openlibrary.py       # imports + backfills

Re-running is safe: books already present (by ISBN) are skipped.
"""
import json
import os
import random
import sqlite3
import ssl
import time
import urllib.parse
import urllib.request

DB_PATH = os.path.join(os.path.dirname(__file__), 'librify.db')
_UA = {'User-Agent': 'Librify/1.0 (library catalogue import)'}
_CTX = ssl.create_default_context()

# Genre -> Open Library subject. Broad spread so the catalogue spans many shelves.
GENRES = {
    'Fiction': 'fiction',
    'Science Fiction': 'science_fiction',
    'Fantasy': 'fantasy',
    'Mystery': 'mystery',
    'Thriller': 'thrillers',
    'Romance': 'romance',
    'Horror': 'horror',
    'Historical Fiction': 'historical_fiction',
    'Classic Literature': 'classic_literature',
    'Poetry': 'poetry',
    'Biography': 'biography',
    'History': 'history',
    'Science': 'science',
    'Philosophy': 'philosophy',
    'Psychology': 'psychology',
    'Business': 'business',
    'Self-Help': 'self-help',
    'Travel': 'travel',
    'Cooking': 'cooking',
    'Art': 'art',
    'Children': "children's_fiction",
    'Young Adult': 'young_adult_fiction',
}
PER_GENRE = 18          # target books per genre
REQUEST_PAUSE = 0.4     # be polite to Open Library


def _get_json(url):
    req = urllib.request.Request(url, headers=_UA)
    with urllib.request.urlopen(req, timeout=15, context=_CTX) as r:
        return json.loads(r.read().decode())


def _first_isbn(doc):
    for i in doc.get('isbn', []) or []:
        digits = ''.join(c for c in i if c.isdigit() or c in 'Xx')
        if len(digits) in (10, 13):
            return digits
    return None


def get_or_create_category(conn, name):
    row = conn.execute('SELECT id FROM categories WHERE name = ?', (name,)).fetchone()
    if row:
        return row[0]
    return conn.execute('INSERT INTO categories (name) VALUES (?)', (name,)).lastrowid


def isbn_taken(conn, isbn):
    return conn.execute('SELECT 1 FROM books WHERE isbn = ?', (isbn,)).fetchone() is not None


def import_genre(conn, genre, subject):
    url = ('https://openlibrary.org/search.json?'
           + urllib.parse.urlencode({
               'subject': subject,
               'fields': 'key,title,author_name,cover_i,isbn,first_publish_year',
               'limit': PER_GENRE * 3,   # over-fetch; many rows lack a cover/author
               'sort': 'editions',
           }))
    try:
        data = _get_json(url)
    except Exception as e:
        print(f'  ! {genre}: fetch failed ({e})')
        return 0

    cat_id = get_or_create_category(conn, genre)
    added = 0
    for doc in data.get('docs', []):
        if added >= PER_GENRE:
            break
        cover = doc.get('cover_i')
        authors = doc.get('author_name') or []
        title = (doc.get('title') or '').strip()
        if not cover or not authors or not title:
            continue                      # need a real cover + author + title
        author = authors[0].strip()
        isbn = _first_isbn(doc) or f'OL{cover}'
        if isbn_taken(conn, isbn):
            continue

        total = random.randint(1, 5)
        book_id = conn.execute(
            '''INSERT INTO books (isbn, title, author, category_id, edition, cover_id,
                                  total_copies, available_copies)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
            (isbn, title[:250], author[:120], cat_id,
             str(doc.get('first_publish_year') or ''), cover, total, total)
        ).lastrowid
        for _ in range(total):
            conn.execute(
                "INSERT INTO copies (book_id, condition, status, location) "
                "VALUES (?, 'Good', 'Available', ?)",
                (book_id, f'{genre[:3].upper()}-{random.randint(1, 40)}')
            )
        added += 1

    conn.commit()
    print(f'  + {genre}: {added} books')
    time.sleep(REQUEST_PAUSE)
    return added


def backfill_covers(conn):
    """Give existing cover-less books an Open Library cover_id via their ISBN."""
    rows = conn.execute(
        "SELECT id, isbn FROM books WHERE cover_id IS NULL AND isbn NOT LIKE 'OL%'"
    ).fetchall()
    if not rows:
        return 0
    print(f'Backfilling covers for {len(rows)} existing books...')
    fixed = 0
    for bid, isbn in rows:
        try:
            data = _get_json(f'https://openlibrary.org/isbn/{urllib.parse.quote(isbn)}.json')
            covers = data.get('covers') or []
            cover = next((c for c in covers if isinstance(c, int) and c > 0), None)
            if cover:
                conn.execute('UPDATE books SET cover_id = ? WHERE id = ?', (cover, bid))
                fixed += 1
        except Exception:
            pass
        time.sleep(REQUEST_PAUSE)
    conn.commit()
    print(f'  backfilled {fixed} covers')
    return fixed


def main():
    if not os.path.exists(DB_PATH):
        raise SystemExit(f'Database not found at {DB_PATH}')
    conn = sqlite3.connect(DB_PATH)
    conn.execute('PRAGMA foreign_keys = ON')
    try:
        # Require the cover_id column (run migrate_add_cover_id.py first).
        cols = [r[1] for r in conn.execute('PRAGMA table_info(books)')]
        if 'cover_id' not in cols:
            raise SystemExit('books.cover_id missing — run: python migrate_add_cover_id.py')

        before = conn.execute('SELECT COUNT(*) FROM books').fetchone()[0]
        total_added = 0
        for genre, subject in GENRES.items():
            total_added += import_genre(conn, genre, subject)
        backfill_covers(conn)
        after = conn.execute('SELECT COUNT(*) FROM books').fetchone()[0]
        print(f'\nImport complete: +{total_added} books ({before} -> {after} total).')
    finally:
        conn.close()


if __name__ == '__main__':
    main()
