"""
Migration: paid membership + member preferences.

Membership is no longer free — a member pays the library's fee (via the library's
uploaded UPI QR) and submits their UPI reference; an admin manually verifies the
payment before the membership activates. New members also pick favourite genres
and authors once, which seeds the recommendation engine at cold-start.

Adds:
  • library.payment_qr        — base64 data-URI of the library's uploaded payment
                                QR (stored in-DB so it survives ephemeral hosts).
  • membership_fee /          — configurable settings (₹ fee per period, and the
    membership_period_days       period length in days). Seeded to 500 / 30.
  • membership_payments       — one row per payment attempt, manually verified.
  • members.onboarded_prefs   — 0 until the member completes the genre/author
                                step. EXISTING members are set to 1 (no nagging).
  • member_preferences        — favourite categories / authors per member.

Additive and safe to re-run.
Run once: python migrate_add_paid_membership.py
"""
import sqlite3, os

DB_PATH = os.path.join(os.path.dirname(__file__), 'librify.db')

conn = sqlite3.connect(DB_PATH)


def _has_column(table, col):
    return any(r[1] == col for r in conn.execute(f'PRAGMA table_info({table})').fetchall())


# ── library.payment_qr ──────────────────────────────────────────────────────
if not _has_column('library', 'payment_qr'):
    conn.execute('ALTER TABLE library ADD COLUMN payment_qr TEXT')
    print('  + library.payment_qr')

# ── membership settings (seed only if absent) ───────────────────────────────
conn.execute(
    "INSERT OR IGNORE INTO library_settings (key, value, description) VALUES "
    "('membership_fee', '500', 'Membership fee in rupees per period')"
)
conn.execute(
    "INSERT OR IGNORE INTO library_settings (key, value, description) VALUES "
    "('membership_period_days', '30', 'Length of one paid membership period in days')"
)
print('  + membership_fee / membership_period_days settings')

# ── membership_payments ─────────────────────────────────────────────────────
conn.execute('''CREATE TABLE IF NOT EXISTS membership_payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES members(id),
    amount REAL NOT NULL,
    upi_ref TEXT NOT NULL,
    period_days INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'Submitted',   -- Submitted / Verified / Rejected
    submitted_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    verified_by INTEGER REFERENCES users(id),
    verified_at DATETIME,
    note TEXT
)''')
conn.execute('CREATE INDEX IF NOT EXISTS idx_mpay_member_status ON membership_payments(member_id, status)')
conn.execute('CREATE INDEX IF NOT EXISTS idx_mpay_status        ON membership_payments(status)')
print('  + membership_payments table')

# ── members.onboarded_prefs (existing members = already onboarded) ──────────
if not _has_column('members', 'onboarded_prefs'):
    conn.execute('ALTER TABLE members ADD COLUMN onboarded_prefs INTEGER DEFAULT 0')
    conn.execute('UPDATE members SET onboarded_prefs = 1')
    print('  + members.onboarded_prefs (existing members = onboarded)')

# ── member_preferences ──────────────────────────────────────────────────────
conn.execute('''CREATE TABLE IF NOT EXISTS member_preferences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES members(id),
    pref_type TEXT NOT NULL,                     -- 'category' | 'author'
    category_id INTEGER REFERENCES categories(id),
    author TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(member_id, pref_type, category_id, author)
)''')
conn.execute('CREATE INDEX IF NOT EXISTS idx_member_prefs_member ON member_preferences(member_id)')
print('  + member_preferences table')

conn.commit()
conn.close()
print('Paid-membership migration complete.')
