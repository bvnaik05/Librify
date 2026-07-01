"""
Migration: add performance indexes on foreign-key and status columns.

The original schema shipped with no user indexes, so every per-member /
per-book / per-status query fell back to a full table scan. These indexes
mirror the recurring access patterns in the repositories. They are additive
and safe to re-run (CREATE INDEX IF NOT EXISTS).

Also runs ANALYZE so the query planner has fresh statistics, and VACUUM to
compact the file after the churn from earlier migrations.

Run once: python migrate_add_indexes.py
"""
import sqlite3, os

DB_PATH = os.path.join(os.path.dirname(__file__), 'librify.db')

INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_copies_book_status   ON copies(book_id, status)",
    "CREATE INDEX IF NOT EXISTS idx_books_publisher      ON books(publisher_id)",
    "CREATE INDEX IF NOT EXISTS idx_books_category       ON books(category_id)",
    "CREATE INDEX IF NOT EXISTS idx_books_title          ON books(title)",
    "CREATE INDEX IF NOT EXISTS idx_issues_member_status ON book_issues(member_id, status)",
    "CREATE INDEX IF NOT EXISTS idx_issues_status_due    ON book_issues(status, due_date)",
    "CREATE INDEX IF NOT EXISTS idx_issues_copy          ON book_issues(copy_id)",
    "CREATE INDEX IF NOT EXISTS idx_issues_issued_by     ON book_issues(issued_by)",
    "CREATE INDEX IF NOT EXISTS idx_returns_issue        ON book_returns(issue_id)",
    "CREATE INDEX IF NOT EXISTS idx_returns_processed_by ON book_returns(processed_by)",
    "CREATE INDEX IF NOT EXISTS idx_fines_member_status  ON fines(member_id, status)",
    "CREATE INDEX IF NOT EXISTS idx_fines_return         ON fines(return_id)",
    "CREATE INDEX IF NOT EXISTS idx_fines_collected_by   ON fines(collected_by)",
    "CREATE INDEX IF NOT EXISTS idx_waitlist_book_status ON waitlist(book_id, status)",
    "CREATE INDEX IF NOT EXISTS idx_waitlist_member      ON waitlist(member_id)",
    "CREATE INDEX IF NOT EXISTS idx_donations_copy       ON book_donations(copy_id)",
    "CREATE INDEX IF NOT EXISTS idx_purchases_copy       ON book_purchases(copy_id)",
    "CREATE INDEX IF NOT EXISTS idx_discards_copy        ON book_discards(copy_id)",
    "CREATE INDEX IF NOT EXISTS idx_rentals_member       ON digital_rentals(member_id)",
    "CREATE INDEX IF NOT EXISTS idx_rentals_status       ON digital_rentals(status)",
    "CREATE INDEX IF NOT EXISTS idx_audit_timestamp      ON audit_log(timestamp)",
    "CREATE INDEX IF NOT EXISTS idx_audit_user           ON audit_log(user_id)",
    "CREATE INDEX IF NOT EXISTS idx_audit_entity         ON audit_log(entity_type, entity_id)",
]

conn = sqlite3.connect(DB_PATH)
for stmt in INDEXES:
    conn.execute(stmt)
conn.commit()
conn.execute("ANALYZE")
conn.commit()
conn.execute("VACUUM")
conn.close()
print(f"Index migration complete: {len(INDEXES)} indexes ensured, ANALYZE + VACUUM done.")
