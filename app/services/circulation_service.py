from app.repositories import circulation_repository, member_repository
from datetime import date, timedelta

FINE_PER_DAY = 5  # rupees per overdue day

def issue_book(copy_id, member_id, issued_by=1):
    # Rule 1 — member must be active
    member = member_repository.get_member_by_id(member_id)
    if not member or member['status'] != 'Active':
        raise ValueError("Member is not active")

    issue_date = date.today()
    due_date = issue_date + timedelta(days=14)

    circulation_repository.create_issue(
        copy_id=copy_id,
        member_id=member_id,
        issued_by=issued_by,
        issue_date=issue_date.isoformat(),
        due_date=due_date.isoformat()
    )

def return_book(issue_id, condition_at_return, processed_by=1, notes=''):
    issue = circulation_repository.get_active_issue(issue_id)
    if not issue:
        raise ValueError("No active issue found")

    return_date = date.today()

    # due_date may come back as a date object or string depending on SQLite
    # Convert to string first, then parse safely
    raw_due_date = issue['due_date']
    if isinstance(raw_due_date, str):
        due_date = date.fromisoformat(raw_due_date)
    else:
        # Already a date object — use directly
        due_date = raw_due_date

    # Calculate overdue fine
    fine_amount = 0
    if return_date > due_date:
        overdue_days = (return_date - due_date).days
        fine_amount = overdue_days * FINE_PER_DAY

    circulation_repository.create_return(
        issue_id=issue_id,
        return_date=return_date.isoformat(),
        condition_at_return=condition_at_return,
        processed_by=processed_by,
        copy_id=issue['copy_id'],
        notes=notes
    )
    # Record fine if applicable
    if fine_amount > 0:
        return_id = circulation_repository.get_return_id_for_issue(issue_id)
        if return_id:
            circulation_repository.record_fine(
                return_id=return_id,
                member_id=issue['member_id'],
                fine_type='Overdue',
                amount=fine_amount
            )

    # Notify next person on waitlist for this book
    member_repository.notify_next_on_waitlist(issue['book_id'])

    return fine_amount