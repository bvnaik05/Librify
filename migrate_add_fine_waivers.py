"""
Migration: fee-waiver credit (Wordplay vouchers reduce real fines, coupon-style).

Adds:
  • fines.waived            — rupees already knocked off this fine by credit.
                              Effective payable = amount - waived. When it
                              reaches the amount the fine's status becomes
                              'Waived' (settled, drops out of Unpaid filters).
  • game_vouchers.credit_remaining — unused rupees of a redeemed voucher; the
                              member's "waiver wallet" is the sum of these over
                              Active vouchers.
  • fine_waivers            — audit trail of every rupee of credit applied to a
                              fine (or collected at the desk).

Additive and safe to re-run.
Run once: python migrate_add_fine_waivers.py
"""
import sqlite3, os

DB_PATH = os.path.join(os.path.dirname(__file__), 'librify.db')

conn = sqlite3.connect(DB_PATH)


def _has_column(table, col):
    return any(r[1] == col for r in conn.execute(f'PRAGMA table_info({table})').fetchall())


if not _has_column('fines', 'waived'):
    conn.execute('ALTER TABLE fines ADD COLUMN waived REAL NOT NULL DEFAULT 0')
    print('  + fines.waived')

if not _has_column('game_vouchers', 'credit_remaining'):
    conn.execute('ALTER TABLE game_vouchers ADD COLUMN credit_remaining REAL')
    # Existing Active vouchers start with their full face value available.
    conn.execute("UPDATE game_vouchers SET credit_remaining = fine_credit WHERE credit_remaining IS NULL")
    print('  + game_vouchers.credit_remaining')

conn.execute('''CREATE TABLE IF NOT EXISTS fine_waivers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES members(id),
    fine_id INTEGER REFERENCES fines(id),
    voucher_id INTEGER REFERENCES game_vouchers(id),
    amount REAL NOT NULL,
    note TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
)''')
conn.execute('CREATE INDEX IF NOT EXISTS idx_fine_waivers_member ON fine_waivers(member_id)')
conn.execute('CREATE INDEX IF NOT EXISTS idx_fine_waivers_fine   ON fine_waivers(fine_id)')

conn.commit()
conn.close()
print('Fine-waiver migration complete.')
