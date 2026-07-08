"""
Due-date reminder agent.

Finds every active loan that falls due *tomorrow* and emails the borrowing
member a crisp reminder at their registered address — the book title, the due
date, and a nudge to renew it themselves from the member portal to avoid a
fine, signed off in the name of the library they belong to.

Idempotent: a small `reminder_log` table records which (issue, due_date) pairs
have already been reminded, so running the agent repeatedly in a day (or after
a crash) never double-mails anyone. Reminders are keyed by due_date too, so a
loan that is renewed and later approaches a *new* due date is reminded again.
"""
import logging
from datetime import date, timedelta

from app.database import get_db
from app.repositories import user_repository
from app.services import email_service, library_service

logger = logging.getLogger(__name__)


def _fine_per_day():
    val = user_repository.get_setting('fine_per_day')
    try:
        return float(val)
    except (TypeError, ValueError):
        return 5.0


def _ensure_log_table(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS reminder_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            issue_id INTEGER NOT NULL,
            due_date DATE NOT NULL,
            kind TEXT NOT NULL DEFAULT 'due_soon',
            sent_to TEXT,
            sent_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(issue_id, due_date, kind)
        )
    ''')


def _due_tomorrow(db, target_due):
    """Active loans due on `target_due` whose member has an email on file and
    who haven't already been reminded for this due date."""
    return db.execute('''
        SELECT bi.id AS issue_id, bi.due_date,
               m.first_name, m.last_name, m.email, m.member_code,
               b.title, b.author
        FROM book_issues bi
        JOIN members m ON bi.member_id = m.id
        JOIN copies c  ON bi.copy_id = c.id
        JOIN books b   ON c.book_id = b.id
        WHERE bi.status = 'Active'
          AND bi.due_date = ?
          AND m.email IS NOT NULL AND TRIM(m.email) <> ''
          AND NOT EXISTS (
              SELECT 1 FROM reminder_log rl
              WHERE rl.issue_id = bi.id AND rl.due_date = bi.due_date
                AND rl.kind = 'due_soon'
          )
        ORDER BY m.email
    ''', (target_due,)).fetchall()


def _compose(row, library_name, due_date):
    """Return (subject, body) for one reminder. Crisp and to the point."""
    name = row['first_name'] or 'there'
    title = row['title']
    due_str = due_date.strftime('%d %b %Y')

    subject = f'Reminder: "{title}" is due tomorrow ({due_str})'
    body = (
        f"Hi {name},\n\n"
        f"This is a friendly reminder that your borrowed book \"{title}\" "
        f"is due tomorrow, {due_str}.\n\n"
        f"To avoid a late fine, you can renew it yourself from the member "
        f"portal any time before it falls due — just sign in and open your "
        f"loans to renew in a click.\n\n"
        f"Thank you for your continued belief in {library_name}. We're glad "
        f"to have you as a reader.\n\n"
        f"Warm regards,\n"
        f"{library_name}"
    )
    return subject, body


def send_due_reminders(target_due=None, dry_run=False):
    """Send reminders for loans due the day after `target_due` defaults to
    today (i.e. loans due tomorrow). Returns a summary dict.

    dry_run=True composes and logs but neither emails nor records anything.
    """
    db = get_db()
    _ensure_log_table(db)

    base = target_due or date.today()
    due = base + timedelta(days=1)
    due_iso = due.isoformat()

    lib = library_service.get_library()
    library_name = (lib['name'] if lib else None) or 'your library'

    rows = _due_tomorrow(db, due_iso)
    sent, failed = 0, 0

    for row in rows:
        subject, body = _compose(row, library_name, due)
        if dry_run:
            logger.info('[dry-run] would remind %s about "%s" (due %s)',
                        row['email'], row['title'], due_iso)
            sent += 1
            continue

        ok = email_service.send_email(row['email'], subject, body, from_name=library_name)
        if ok:
            db.execute(
                'INSERT OR IGNORE INTO reminder_log (issue_id, due_date, kind, sent_to) '
                "VALUES (?, ?, 'due_soon', ?)",
                (row['issue_id'], due_iso, row['email'])
            )
            sent += 1
        else:
            failed += 1

    if not dry_run:
        db.commit()

    summary = {
        'due_date': due_iso,
        'candidates': len(rows),
        'sent': sent,
        'failed': failed,
        'library': library_name,
        'smtp_configured': email_service.is_configured(),
        'dry_run': dry_run,
    }
    logger.info('Due-date reminders: %s', summary)
    return summary


# ── Overdue notices (manual "Send reminders now" button) ────────────────────
# Distinct, firmer message for loans already past their due date. Deduped once
# per loan for its current due_date, so a member is emailed a single overdue
# notice per overdue episode (a renewal creates a new due_date → a fresh
# episode; the same episode is never re-mailed however often staff click).

def _overdue_loans(db, today_iso):
    return db.execute('''
        SELECT bi.id AS issue_id, bi.due_date,
               m.first_name, m.last_name, m.email, m.member_code,
               b.title, b.author
        FROM book_issues bi
        JOIN members m ON bi.member_id = m.id
        JOIN copies c  ON bi.copy_id = c.id
        JOIN books b   ON c.book_id = b.id
        WHERE bi.status = 'Active'
          AND bi.due_date < ?
          AND m.email IS NOT NULL AND TRIM(m.email) <> ''
          AND NOT EXISTS (
              SELECT 1 FROM reminder_log rl
              WHERE rl.issue_id = bi.id AND rl.due_date = bi.due_date
                AND rl.kind = 'overdue'
          )
        ORDER BY bi.due_date ASC
    ''', (today_iso,)).fetchall()


def _compose_overdue(row, library_name, today, fine_per_day):
    name = row['first_name'] or 'there'
    title = row['title']
    due = date.fromisoformat(row['due_date']) if isinstance(row['due_date'], str) else row['due_date']
    days = (today - due).days
    accrued = days * fine_per_day
    due_str = due.strftime('%d %b %Y')

    subject = f'Overdue: "{title}" — please return or renew'
    body = (
        f"Hi {name},\n\n"
        f"Our records show that \"{title}\" was due on {due_str} and is now "
        f"{days} day{'s' if days != 1 else ''} overdue. A late fine of "
        f"₹{accrued:.0f} has accrued so far and grows each day it stays out.\n\n"
        f"Please return the book at your earliest convenience, or renew it from "
        f"the member portal to stop further fines from adding up.\n\n"
        f"Thank you for your continued belief in {library_name}.\n\n"
        f"Regards,\n"
        f"{library_name}"
    )
    return subject, body


def send_overdue_notices(dry_run=False):
    """Email members whose active loans are already past due. Returns a summary.
    Deduped so each overdue episode is mailed at most once."""
    db = get_db()
    _ensure_log_table(db)

    today = date.today()
    today_iso = today.isoformat()
    fine_per_day = _fine_per_day()

    lib = library_service.get_library()
    library_name = (lib['name'] if lib else None) or 'your library'

    rows = _overdue_loans(db, today_iso)
    sent, failed = 0, 0

    for row in rows:
        subject, body = _compose_overdue(row, library_name, today, fine_per_day)
        if dry_run:
            logger.info('[dry-run] would send overdue notice to %s about "%s"',
                        row['email'], row['title'])
            sent += 1
            continue

        ok = email_service.send_email(row['email'], subject, body, from_name=library_name)
        if ok:
            db.execute(
                'INSERT OR IGNORE INTO reminder_log (issue_id, due_date, kind, sent_to) '
                "VALUES (?, ?, 'overdue', ?)",
                (row['issue_id'], row['due_date'], row['email'])
            )
            sent += 1
        else:
            failed += 1

    if not dry_run:
        db.commit()

    summary = {
        'as_of': today_iso,
        'candidates': len(rows),
        'sent': sent,
        'failed': failed,
        'library': library_name,
        'smtp_configured': email_service.is_configured(),
        'dry_run': dry_run,
    }
    logger.info('Overdue notices: %s', summary)
    return summary
