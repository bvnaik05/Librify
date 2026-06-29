"""
Migration: add digital_rentals table for the online rental feature.
Run once: python migrate_digital_rentals.py
"""
import sqlite3, os

DB_PATH = os.path.join(os.path.dirname(__file__), 'librify.db')

sql = """
CREATE TABLE IF NOT EXISTS digital_rentals (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id       INTEGER NOT NULL REFERENCES members(id),
    book_id         INTEGER NOT NULL REFERENCES books(id),
    gutenberg_id    INTEGER,
    rental_start    DATE NOT NULL,
    rental_end      DATE NOT NULL,
    amount          REAL NOT NULL DEFAULT 15.0,
    status          TEXT NOT NULL DEFAULT 'Active'
);
"""

conn = sqlite3.connect(DB_PATH)
conn.execute(sql)
conn.commit()
conn.close()
print("digital_rentals table ready.")
"""

Also patch schema.sql for reference.
"""
