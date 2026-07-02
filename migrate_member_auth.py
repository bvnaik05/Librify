"""
Migration: member self-service auth (email/password + Google Sign-In).

Members can now create their own portal account, so the members table gains:
  - password_hash  set for email/password signups (NULL for Google-only)
  - google_sub     Google's stable account id ("sub" claim) for OAuth logins
  - avatar_url     profile picture from Google, shown in the portal nav
  - created_at     when the account row was created
  - last_login     updated on every successful login

google_sub gets a unique index (one member per Google account) and email gets
an explicit index since every email/password login looks it up. Additive and
safe to re-run.

Run once: python migrate_member_auth.py
"""
import sqlite3, os

DB_PATH = os.path.join(os.path.dirname(__file__), 'librify.db')

COLUMNS = [
    ("password_hash", "TEXT"),
    ("google_sub",    "TEXT"),
    ("avatar_url",    "TEXT"),
    ("created_at",    "DATETIME"),
    ("last_login",    "DATETIME"),
]

INDEXES = [
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_members_google_sub ON members(google_sub) WHERE google_sub IS NOT NULL",
    "CREATE INDEX IF NOT EXISTS idx_members_email ON members(email)",
]

def main():
    db = sqlite3.connect(DB_PATH)
    existing = {row[1] for row in db.execute("PRAGMA table_info(members)")}
    for name, coltype in COLUMNS:
        if name not in existing:
            db.execute(f"ALTER TABLE members ADD COLUMN {name} {coltype}")
            print(f"added members.{name}")
        else:
            print(f"members.{name} already present — skipped")
    for stmt in INDEXES:
        db.execute(stmt)
    db.commit()
    db.close()
    print("member auth migration complete")

if __name__ == '__main__':
    main()
