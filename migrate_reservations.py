"""
Migration: reservation lifecycle support on the waitlist table.
  - waitlist.notified_date  — when a copy was held for the member
  - waitlist.expiry_date    — pickup deadline for a held (Notified) reservation
  - library_settings row 'reservation_hold_days'
Run once: python migrate_reservations.py
"""
import sqlite3, os

DB_PATH = os.path.join(os.path.dirname(__file__), 'librify.db')

conn = sqlite3.connect(DB_PATH)

cols = {row[1] for row in conn.execute("PRAGMA table_info(waitlist)")}
if 'notified_date' not in cols:
    conn.execute("ALTER TABLE waitlist ADD COLUMN notified_date DATE")
if 'expiry_date' not in cols:
    conn.execute("ALTER TABLE waitlist ADD COLUMN expiry_date DATE")

conn.execute(
    "INSERT OR IGNORE INTO library_settings (key, value, description) VALUES "
    "('reservation_hold_days', '3', "
    "'Days a returned copy is held for the next reserver before the reservation expires')"
)

conn.commit()
conn.close()
print("Reservation migration complete: waitlist.notified_date/expiry_date + reservation_hold_days ready.")
