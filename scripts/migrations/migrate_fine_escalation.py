"""
Migration: auto fine escalation support.
  - members.auto_suspended flag (1 = suspended by the automation, not an admin)
  - library_settings row 'overdue_suspend_days'
Run once: python migrate_fine_escalation.py
"""
import sqlite3, os

DB_PATH = os.path.join(os.path.dirname(__file__), 'librify.db')

conn = sqlite3.connect(DB_PATH)

# Flag distinguishing automation-driven suspensions from manual admin ones,
# so only automation suspensions are auto-reversed once the debt is cleared.
cols = {row[1] for row in conn.execute("PRAGMA table_info(members)")}
if 'auto_suspended' not in cols:
    conn.execute("ALTER TABLE members ADD COLUMN auto_suspended INTEGER DEFAULT 0")

conn.execute(
    "INSERT OR IGNORE INTO library_settings (key, value, description) VALUES "
    "('overdue_suspend_days', '40', "
    "'Days overdue after which a member is automatically suspended')"
)

conn.commit()
conn.close()
print("Fine-escalation migration complete: members.auto_suspended + overdue_suspend_days ready.")
