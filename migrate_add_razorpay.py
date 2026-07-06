"""
Migration: Razorpay membership payments.

Adds provider + Razorpay order/payment identifiers to membership_payments so an
online Razorpay payment can be recorded and auto-confirmed (its callback
signature is verified server-side), eliminating manual verification. Existing
manual rows keep provider='manual'.

Additive and safe to re-run.
Run once: python migrate_add_razorpay.py
"""
import sqlite3, os

DB_PATH = os.path.join(os.path.dirname(__file__), 'librify.db')

conn = sqlite3.connect(DB_PATH)


def _has_column(table, col):
    return any(r[1] == col for r in conn.execute(f'PRAGMA table_info({table})').fetchall())


for col, ddl in [
    ('provider',            "ALTER TABLE membership_payments ADD COLUMN provider TEXT NOT NULL DEFAULT 'manual'"),
    ('razorpay_order_id',   "ALTER TABLE membership_payments ADD COLUMN razorpay_order_id TEXT"),
    ('razorpay_payment_id', "ALTER TABLE membership_payments ADD COLUMN razorpay_payment_id TEXT"),
]:
    if not _has_column('membership_payments', col):
        conn.execute(ddl)
        print(f'  + membership_payments.{col}')

conn.execute('CREATE INDEX IF NOT EXISTS idx_mpay_rzp_order ON membership_payments(razorpay_order_id)')

conn.commit()
conn.close()
print('Razorpay migration complete.')
