"""
Migration: remove the online reader / e-book feature's database artifacts.

The "Read Online" reader, Gutenberg integration and digital rentals were
removed from the app. This drops what they left behind in an existing DB:
  - tables:  digital_rentals, book_content_cache, book_meta_cache
  - columns: books.gutenberg_id, books.gutenberg_checked
             (dropped via ALTER TABLE ... DROP COLUMN — needs SQLite >= 3.35;
              their rental indexes go away automatically with the tables)

Safe to re-run (every step checks existence first) and takes a timestamped
backup of the DB before touching anything. Run once: python migrate_remove_reader.py
"""
import os
import shutil
import sqlite3
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), 'librify.db')

DROP_TABLES = ['digital_rentals', 'book_content_cache', 'book_meta_cache']
DROP_BOOK_COLUMNS = ['gutenberg_id', 'gutenberg_checked']


def _table_exists(conn, name):
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def _column_exists(conn, table, column):
    cols = [r[1] for r in conn.execute(f'PRAGMA table_info({table})')]
    return column in cols


def main():
    if not os.path.exists(DB_PATH):
        raise SystemExit(f'Database not found at {DB_PATH}')

    # 1. Backup first — this is a destructive, one-way change.
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    backup = f'{DB_PATH}.{stamp}.bak'
    shutil.copy2(DB_PATH, backup)
    print(f'Backup written: {backup}')

    conn = sqlite3.connect(DB_PATH)
    try:
        books_before = conn.execute('SELECT COUNT(*) FROM books').fetchone()[0]

        # 2. Drop the orphaned tables (rental indexes drop with them).
        for t in DROP_TABLES:
            if _table_exists(conn, t):
                conn.execute(f'DROP TABLE {t}')
                print(f'  dropped table  {t}')
            else:
                print(f'  (skip) table   {t} not present')

        # 3. Drop the Gutenberg columns from books.
        for col in DROP_BOOK_COLUMNS:
            if _column_exists(conn, 'books', col):
                conn.execute(f'ALTER TABLE books DROP COLUMN {col}')
                print(f'  dropped column books.{col}')
            else:
                print(f'  (skip) column  books.{col} not present')

        conn.commit()

        books_after = conn.execute('SELECT COUNT(*) FROM books').fetchone()[0]
        assert books_before == books_after, (
            f'Book count changed! {books_before} -> {books_after}. '
            f'Restore from {backup}.'
        )

        # 4. Reclaim the freed space.
        conn.execute('VACUUM')
        conn.commit()
    finally:
        conn.close()

    print(f'Done. books rows intact: {books_after}. Backup kept at {backup}.')


if __name__ == '__main__':
    main()
