"""
Due-date reminder agent — runnable entry point.

Emails every member whose borrowed book is due *tomorrow*, reminding them to
renew from the portal to avoid a fine. Designed to be run once a day by a
scheduler (Windows Task Scheduler / cron).

Usage (from the project root, using the project venv):
    python -m scripts.send_due_reminders            # send for tomorrow's due loans
    python -m scripts.send_due_reminders --dry-run  # show what would be sent, send nothing

Schedule it daily, e.g. Windows Task Scheduler running:
    C:\\path\\to\\venv\\Scripts\\python.exe -m scripts.send_due_reminders
    (Start in: the project root directory)

Email delivery uses the SMTP_* settings (see app/config.py). With no SMTP host
configured the agent runs in console mode: it prints each message it would send
so you can verify the flow before wiring up a real mailbox.
"""
import argparse
import sys
from pathlib import Path

# Allow `python scripts/send_due_reminders.py` as well as `-m scripts...`.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app
from app.services import reminder_service


def main():
    parser = argparse.ArgumentParser(description='Send due-tomorrow book reminders.')
    parser.add_argument('--dry-run', action='store_true',
                        help='Compose and list reminders without sending or recording.')
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        summary = reminder_service.send_due_reminders(dry_run=args.dry_run)

    mode = 'DRY RUN' if summary['dry_run'] else (
        'SMTP' if summary['smtp_configured'] else 'CONSOLE (no SMTP configured)')
    print(f"Due-date reminders [{mode}]")
    print(f"  Library:    {summary['library']}")
    print(f"  Due date:   {summary['due_date']}")
    print(f"  Candidates: {summary['candidates']}")
    print(f"  Sent:       {summary['sent']}")
    print(f"  Failed:     {summary['failed']}")
    # Non-zero exit if any send failed, so a scheduler can flag the run.
    return 1 if summary['failed'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
