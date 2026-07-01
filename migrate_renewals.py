"""
Migration: add online-renewal support.
  - book_issues.renewal_count / last_renewed_date
  - library_settings row 'max_renewals'
Run once: python migrate_renewals.py
"""
import sqlite3, os

DB_PATH = os.path.join(os.path.dirname(__file__), 'librify.db')

conn = sqlite3.connect(DB_PATH)

# Add columns to book_issues (ignore if they already exist)
existing = {row[1] for row in conn.execute("PRAGMA table_info(book_issues)")}
if 'renewal_count' not in existing:
    conn.execute("ALTER TABLE book_issues ADD COLUMN renewal_count INTEGER DEFAULT 0")
if 'last_renewed_date' not in existing:
    conn.execute("ALTER TABLE book_issues ADD COLUMN last_renewed_date DATE")

# Seed the configurable renewal cap
conn.execute(
    "INSERT OR IGNORE INTO library_settings (key, value, description) VALUES "
    "('max_renewals', '2', 'Maximum times a member can renew a book online before returning it')"
)

conn.commit()
conn.close()
print("Renewal migration complete: book_issues columns + max_renewals setting ready.")
