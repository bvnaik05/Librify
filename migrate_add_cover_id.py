"""
Migration: add books.cover_id (Open Library cover identifier).

Cover-by-id (https://covers.openlibrary.org/b/id/{cover_id}-M.jpg) is far more
reliable than guessing a cover by ISBN, because the book was imported from Open
Library together with the exact cover the record points at. NULL means "no OL
cover known" — the portal then shows a generated colour cover.

Additive and safe to re-run.
Run once: python migrate_add_cover_id.py
"""
import sqlite3, os

DB_PATH = os.path.join(os.path.dirname(__file__), 'librify.db')

conn = sqlite3.connect(DB_PATH)


def _has_column(table, col):
    return any(r[1] == col for r in conn.execute(f'PRAGMA table_info({table})').fetchall())


if not _has_column('books', 'cover_id'):
    conn.execute('ALTER TABLE books ADD COLUMN cover_id INTEGER')
    print('  + books.cover_id')
else:
    print('  (skip) books.cover_id already present')

conn.commit()
conn.close()
print('cover_id migration complete.')
