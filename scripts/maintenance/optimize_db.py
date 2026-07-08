"""One-shot database maintenance for Librify.

Safe housekeeping only — no destructive schema rebuilds:

  * integrity + foreign-key checks (reports problems, changes nothing)
  * backfill any NULL members.created_at (older desk-registered rows) from the
    membership start date so every member row is timestamped
  * ensure the members status/approval indexes exist
  * ANALYZE (refresh the query planner's stats) + VACUUM (reclaim free pages)

Run from the project root:  python optimize_db.py
Honours DATABASE_PATH (defaults to librify.db), matching the app config.
"""
import os
import sqlite3
import sys
from datetime import datetime

DB_PATH = os.environ.get('DATABASE_PATH', 'librify.db')

# Indexes the running schema relies on; created only if missing. Mirrors the
# members block in app/sql/schema.sql.
INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_members_approval ON members(approval_status)",
    "CREATE INDEX IF NOT EXISTS idx_members_status   ON members(status)",
]


def main():
    if not os.path.exists(DB_PATH):
        sys.exit(f"Database not found: {DB_PATH}")

    # A dated backup before touching anything.
    backup = f"{DB_PATH}.pre-optimize-{datetime.now():%Y%m%d-%H%M%S}.bak"
    with open(DB_PATH, 'rb') as src, open(backup, 'wb') as dst:
        dst.write(src.read())
    print(f"Backup written: {backup}")

    # isolation_level=None -> autocommit, required for VACUUM.
    con = sqlite3.connect(DB_PATH, isolation_level=None)
    con.row_factory = sqlite3.Row

    print("\n== Integrity checks ==")
    integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
    print(f"  integrity_check   : {integrity}")
    fk = con.execute("PRAGMA foreign_key_check").fetchall()
    print(f"  foreign_key_check : {'OK' if not fk else f'{len(fk)} violation(s): ' + str([tuple(r) for r in fk])}")

    print("\n== Backfill members.created_at ==")
    before = con.execute(
        "SELECT COUNT(*) FROM members WHERE created_at IS NULL OR created_at = ''"
    ).fetchone()[0]
    # Best available timestamp: the membership start date; fall back to now.
    con.execute("""
        UPDATE members
        SET created_at = COALESCE(
            NULLIF(created_at, ''),
            CASE WHEN membership_start IS NOT NULL
                 THEN membership_start || ' 00:00:00' END,
            datetime('now'))
        WHERE created_at IS NULL OR created_at = ''
    """)
    print(f"  rows backfilled   : {before}")

    print("\n== Indexes ==")
    for stmt in INDEXES:
        con.execute(stmt)
        print(f"  ensured           : {stmt.split('idx_')[1].split()[0] if 'idx_' in stmt else stmt}")

    print("\n== Reclaim + stats ==")
    con.execute("ANALYZE")
    print("  ANALYZE           : done")
    page_before = con.execute("PRAGMA page_count").fetchone()[0]
    free_before = con.execute("PRAGMA freelist_count").fetchone()[0]
    con.execute("VACUUM")
    page_after = con.execute("PRAGMA page_count").fetchone()[0]
    page_size = con.execute("PRAGMA page_size").fetchone()[0]
    reclaimed_kb = (page_before - page_after) * page_size / 1024
    print(f"  VACUUM            : {page_before} -> {page_after} pages "
          f"(freed {free_before} free pages, ~{reclaimed_kb:.0f} KB reclaimed)")

    # Data-quality snapshot so any remaining gaps are visible.
    print("\n== Member data quality ==")
    q = con.execute("""
        SELECT COUNT(*) total,
               SUM(CASE WHEN phone IS NULL OR phone='' THEN 1 ELSE 0 END) blank_phone,
               SUM(CASE WHEN email IS NULL OR email='' THEN 1 ELSE 0 END) blank_email,
               SUM(CASE WHEN created_at IS NULL OR created_at='' THEN 1 ELSE 0 END) blank_created
        FROM members
    """).fetchone()
    print(f"  members={q['total']}  blank_phone={q['blank_phone']}  "
          f"blank_email={q['blank_email']}  blank_created_at={q['blank_created']}")
    if q['blank_phone']:
        rows = con.execute(
            "SELECT member_code, first_name, last_name FROM members "
            "WHERE phone IS NULL OR phone='' ORDER BY id"
        ).fetchall()
        print("  -> members still missing a phone (they'll be prompted on next portal login):")
        for r in rows:
            print(f"      {r['member_code']}  {r['first_name']} {r['last_name']}")

    con.close()
    print("\nDone.")


if __name__ == '__main__':
    main()
