"""
Populate the catalogue with more books across many genres.

Open Library is the intended source, but it is frequently slow/unreachable, so
this importer is resilient:

  1. For each genre it TRIES Open Library's search API (a couple of retries).
  2. If Open Library can't be reached, it falls back to a bundled, curated list
     of well-known books for that genre — so the import always succeeds and you
     still get a rich, multi-genre catalogue offline.
  3. Whatever the source, each book is inserted with physical copies. Cover art
     is Open Library's (by cover id when we have one, else by ISBN); a generated
     colour cover always shows in the portal, and the real cover fades in when
     Open Library is reachable from the browser.
  4. Best-effort: it then tries to backfill Open Library cover ids for any books
     that lack one (by title/author search) — skipped silently if OL is down.

Idempotent: books already present (by ISBN) are skipped. Re-run any time.
Run:  python migrate_add_cover_id.py   (once)  then  python import_openlibrary.py
"""
import hashlib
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

GENRE_SUBJECTS = {
    'Fiction': 'fiction',
    'Science Fiction': 'science_fiction',
    'Fantasy': 'fantasy',
    'Mystery & Thriller': 'mystery',
    'Romance': 'romance',
    'Horror': 'horror',
    'Biography & Memoir': 'biography',
    'History': 'history',
    'Science': 'science',
    'Philosophy': 'philosophy',
    'Psychology & Self-Help': 'psychology',
    'Business': 'business',
    'Young Adult': 'young_adult_fiction',
    'Poetry': 'poetry',
}

# Curated fallback — real books per genre, used when Open Library is unreachable.
CURATED = {
    'Fiction': [
        ('To Kill a Mockingbird', 'Harper Lee'), ('1984', 'George Orwell'),
        ('The Great Gatsby', 'F. Scott Fitzgerald'), ('Pride and Prejudice', 'Jane Austen'),
        ('The Catcher in the Rye', 'J. D. Salinger'), ('Lord of the Flies', 'William Golding'),
        ('Of Mice and Men', 'John Steinbeck'), ('The Kite Runner', 'Khaled Hosseini'),
    ],
    'Science Fiction': [
        ('Dune', 'Frank Herbert'), ('Foundation', 'Isaac Asimov'),
        ("Ender's Game", 'Orson Scott Card'), ('The Martian', 'Andy Weir'),
        ('Fahrenheit 451', 'Ray Bradbury'), ('Neuromancer', 'William Gibson'),
        ('Brave New World', 'Aldous Huxley'), ('Ready Player One', 'Ernest Cline'),
    ],
    'Fantasy': [
        ('The Hobbit', 'J. R. R. Tolkien'), ('A Game of Thrones', 'George R. R. Martin'),
        ('The Name of the Wind', 'Patrick Rothfuss'), ('Mistborn: The Final Empire', 'Brandon Sanderson'),
        ('The Lion, the Witch and the Wardrobe', 'C. S. Lewis'), ('American Gods', 'Neil Gaiman'),
        ('The Night Circus', 'Erin Morgenstern'), ('The Way of Kings', 'Brandon Sanderson'),
    ],
    'Mystery & Thriller': [
        ('Gone Girl', 'Gillian Flynn'), ('The Girl with the Dragon Tattoo', 'Stieg Larsson'),
        ('And Then There Were None', 'Agatha Christie'), ('The Da Vinci Code', 'Dan Brown'),
        ('The Silent Patient', 'Alex Michaelides'), ('Big Little Lies', 'Liane Moriarty'),
        ('The Hound of the Baskervilles', 'Arthur Conan Doyle'),
    ],
    'Romance': [
        ('Outlander', 'Diana Gabaldon'), ('Me Before You', 'Jojo Moyes'),
        ('It Ends with Us', 'Colleen Hoover'), ('The Notebook', 'Nicholas Sparks'),
        ('The Hating Game', 'Sally Thorne'), ('Normal People', 'Sally Rooney'),
    ],
    'Horror': [
        ('The Shining', 'Stephen King'), ('It', 'Stephen King'),
        ('Dracula', 'Bram Stoker'), ('Frankenstein', 'Mary Shelley'),
        ('Mexican Gothic', 'Silvia Moreno-Garcia'), ('Bird Box', 'Josh Malerman'),
    ],
    'Biography & Memoir': [
        ('Educated', 'Tara Westover'), ('Becoming', 'Michelle Obama'),
        ('Steve Jobs', 'Walter Isaacson'), ('The Diary of a Young Girl', 'Anne Frank'),
        ('Born a Crime', 'Trevor Noah'), ('I Am Malala', 'Malala Yousafzai'),
        ('Long Walk to Freedom', 'Nelson Mandela'),
    ],
    'History': [
        ('Sapiens', 'Yuval Noah Harari'), ('Guns, Germs, and Steel', 'Jared Diamond'),
        ('The Silk Roads', 'Peter Frankopan'), ('SPQR', 'Mary Beard'),
        ("A People's History of the United States", 'Howard Zinn'),
    ],
    'Science': [
        ('A Brief History of Time', 'Stephen Hawking'), ('The Selfish Gene', 'Richard Dawkins'),
        ('Cosmos', 'Carl Sagan'), ('Astrophysics for People in a Hurry', 'Neil deGrasse Tyson'),
        ('The Gene', 'Siddhartha Mukherjee'), ('Silent Spring', 'Rachel Carson'),
    ],
    'Philosophy': [
        ('Meditations', 'Marcus Aurelius'), ('The Republic', 'Plato'),
        ('Thus Spoke Zarathustra', 'Friedrich Nietzsche'), ('The Prince', 'Niccolo Machiavelli'),
        ("Sophie's World", 'Jostein Gaarder'),
    ],
    'Psychology & Self-Help': [
        ('Thinking, Fast and Slow', 'Daniel Kahneman'), ('Atomic Habits', 'James Clear'),
        ("Man's Search for Meaning", 'Viktor E. Frankl'), ('The Power of Habit', 'Charles Duhigg'),
        ('Quiet', 'Susan Cain'),
    ],
    'Business': [
        ('Zero to One', 'Peter Thiel'), ('The Lean Startup', 'Eric Ries'),
        ('Rich Dad Poor Dad', 'Robert T. Kiyosaki'), ('Good to Great', 'Jim Collins'),
    ],
    'Young Adult': [
        ('The Hunger Games', 'Suzanne Collins'), ('The Fault in Our Stars', 'John Green'),
        ('Percy Jackson: The Lightning Thief', 'Rick Riordan'), ('Divergent', 'Veronica Roth'),
        ('The Perks of Being a Wallflower', 'Stephen Chbosky'),
    ],
    'Poetry': [
        ('Milk and Honey', 'Rupi Kaur'), ('Leaves of Grass', 'Walt Whitman'),
        ('The Sun and Her Flowers', 'Rupi Kaur'),
    ],
}

PER_GENRE_ONLINE = 20
REQUEST_PAUSE = 0.4
TIMEOUT = 12


def _get_json(url, retries=2):
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=_UA)
            with urllib.request.urlopen(req, timeout=TIMEOUT, context=_CTX) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            last = e
            time.sleep(0.6)
    raise last


def _synth_isbn(title, author):
    # Deterministic, unique, clearly-not-a-real-ISBN id so re-runs are idempotent
    # and covers fall back to the generated art (no bogus ISBN cover lookups).
    return 'LB' + hashlib.sha1(f'{title}|{author}'.encode()).hexdigest()[:11].upper()


def get_or_create_category(conn, name):
    row = conn.execute('SELECT id FROM categories WHERE name = ?', (name,)).fetchone()
    return row[0] if row else conn.execute(
        'INSERT INTO categories (name) VALUES (?)', (name,)).lastrowid


def isbn_taken(conn, isbn):
    return conn.execute('SELECT 1 FROM books WHERE isbn = ?', (isbn,)).fetchone() is not None


def insert_book(conn, cat_id, genre, title, author, isbn, cover_id, year=''):
    if isbn_taken(conn, isbn):
        return False
    total = random.randint(1, 5)
    book_id = conn.execute(
        '''INSERT INTO books (isbn, title, author, category_id, edition, cover_id,
                              total_copies, available_copies)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)''',
        (isbn, title[:250], author[:120], cat_id, str(year or ''), cover_id, total, total)
    ).lastrowid
    for _ in range(total):
        conn.execute(
            "INSERT INTO copies (book_id, condition, status, location) VALUES (?, 'Good', 'Available', ?)",
            (book_id, f'{genre[:3].upper()}-{random.randint(1, 40)}')
        )
    return True


def _first_isbn(doc):
    for i in doc.get('isbn', []) or []:
        digits = ''.join(c for c in i if c.isdigit() or c in 'Xx')
        if len(digits) in (10, 13):
            return digits
    return None


def fetch_online(genre, subject):
    """Return a list of (title, author, isbn, cover_id, year) from Open Library,
    or None if OL can't be reached."""
    url = ('https://openlibrary.org/search.json?'
           + urllib.parse.urlencode({
               'subject': subject,
               'fields': 'title,author_name,cover_i,isbn,first_publish_year',
               'limit': PER_GENRE_ONLINE * 3, 'sort': 'editions'}))
    try:
        data = _get_json(url)
    except Exception:
        return None
    out = []
    for doc in data.get('docs', []):
        cover = doc.get('cover_i')
        authors = doc.get('author_name') or []
        title = (doc.get('title') or '').strip()
        if not cover or not authors or not title:
            continue
        out.append((title, authors[0].strip(), _first_isbn(doc) or f'OL{cover}',
                    cover, doc.get('first_publish_year')))
        if len(out) >= PER_GENRE_ONLINE:
            break
    return out


def backfill_covers(conn):
    """Best-effort: fill cover_id (by title/author search) for books lacking one.
    Silently gives up per book if Open Library is unreachable."""
    rows = conn.execute('SELECT id, title, author FROM books WHERE cover_id IS NULL').fetchall()
    if not rows:
        return 0
    print(f'Attempting to backfill covers for {len(rows)} books (needs Open Library)...')
    fixed, consecutive_fail = 0, 0
    for bid, title, author in rows:
        try:
            url = ('https://openlibrary.org/search.json?'
                   + urllib.parse.urlencode({'title': title, 'author': author,
                                             'fields': 'cover_i', 'limit': 1}))
            data = _get_json(url, retries=0)
            docs = data.get('docs') or []
            cover = docs[0].get('cover_i') if docs else None
            if cover:
                conn.execute('UPDATE books SET cover_id = ? WHERE id = ?', (cover, bid))
                fixed += 1
            consecutive_fail = 0
        except Exception:
            consecutive_fail += 1
            if consecutive_fail >= 3:
                print('  Open Library unreachable — skipping remaining backfill.')
                break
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
        cols = [r[1] for r in conn.execute('PRAGMA table_info(books)')]
        if 'cover_id' not in cols:
            raise SystemExit('books.cover_id missing — run: python migrate_add_cover_id.py')

        before = conn.execute('SELECT COUNT(*) FROM books').fetchone()[0]
        online_used = False
        ol_down = False          # circuit breaker: stop probing OL after it fails once
        total_added = 0

        for genre, subject in GENRE_SUBJECTS.items():
            cat_id = get_or_create_category(conn, genre)
            rows = None if ol_down else fetch_online(genre, subject)
            if rows is None and not ol_down:
                ol_down = True   # first failure — don't waste time on the rest
                print('  Open Library unreachable — switching to the curated list.')
            if rows:
                online_used = True
                added = sum(insert_book(conn, cat_id, genre, t, a, i, c, y)
                            for (t, a, i, c, y) in rows)
                print(f'  + {genre}: {added} books (Open Library)')
            else:
                curated = CURATED.get(genre, [])
                added = sum(insert_book(conn, cat_id, genre, t, a, _synth_isbn(t, a), None)
                            for (t, a) in curated)
                print(f'  + {genre}: {added} books (curated fallback)')
            total_added += added
            conn.commit()
            if rows:
                time.sleep(REQUEST_PAUSE)

        if not online_used:
            print('\nNote: Open Library was unreachable — used the bundled curated list.')
            print('Books show generated covers now; re-run later (when OL is up) to fetch real covers.')
        else:
            # OL is reachable — enrich any cover-less books with real cover ids.
            backfill_covers(conn)

        after = conn.execute('SELECT COUNT(*) FROM books').fetchone()[0]
        print(f'\nImport complete: +{total_added} books ({before} -> {after} total).')
    finally:
        conn.close()


if __name__ == '__main__':
    main()
