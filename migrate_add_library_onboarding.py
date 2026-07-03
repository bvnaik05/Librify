"""
Migration: library onboarding — a single-library identity + member approval.

Adds:
  • library                  — one row describing THIS library (name, contact,
                               address) plus the join_code members register with.
                               The app is "configured" once this row exists.
  • members.approval_status  — 'Pending' | 'Approved' | 'Rejected'. New self-
                               service signups land Pending until a librarian
                               approves; the column defaults to 'Approved' so
                               every existing member (and any staff-created one)
                               keeps working untouched.

Additive and safe to re-run.
Run once: python migrate_add_library_onboarding.py
"""
import sqlite3, os

DB_PATH = os.path.join(os.path.dirname(__file__), 'librify.db')

conn = sqlite3.connect(DB_PATH)


def _has_column(table, col):
    return any(r[1] == col for r in conn.execute(f'PRAGMA table_info({table})').fetchall())


conn.execute('''CREATE TABLE IF NOT EXISTS library (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    join_code TEXT NOT NULL UNIQUE,
    address TEXT,
    city TEXT,
    contact_email TEXT,
    contact_phone TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
)''')
print('  + library table')

if not _has_column('members', 'approval_status'):
    # Existing rows inherit the DEFAULT, i.e. everyone already in the system is
    # treated as already-approved.
    conn.execute("ALTER TABLE members ADD COLUMN approval_status TEXT NOT NULL DEFAULT 'Approved'")
    print('  + members.approval_status (existing members = Approved)')

conn.execute('CREATE INDEX IF NOT EXISTS idx_members_approval ON members(approval_status)')

conn.commit()
conn.close()
print('Library-onboarding migration complete.')
