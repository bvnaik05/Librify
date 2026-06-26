from app.repositories import circulation_repository, member_repository, user_repository
from datetime import date, timedelta

_CONDITION_RANK = {'Good': 0, 'Fair': 1, 'Poor': 2}


def _get_setting(key, default):
    val = user_repository.get_setting(key)
    if val is None:
        return default
    try:
        return type(default)(val)
    except (ValueError, TypeError):
        return default


def issue_book(copy_id, member_id, issued_by=1):
    member = member_repository.get_member_by_id(member_id)
    if not member:
        raise ValueError("Member not found")
    if member['status'] == 'Suspended':
        raise ValueError("Member account is suspended")
    if member['status'] == 'Expired':
        raise ValueError("Member's membership has expired")

    expiry = member['membership_expiry']
    if isinstance(expiry, str):
        expiry = date.fromisoformat(expiry)
    if expiry < date.today():
        raise ValueError("Member's membership has expired")

    if member['status'] != 'Active':
        raise ValueError("Member is not active")

    max_books = _get_setting('max_books_per_member', 3)
    active_count = circulation_repository.count_active_issues_for_member(member_id)
    if active_count >= max_books:
        raise ValueError(
            f"Member has reached the borrowing limit of {max_books} book(s). "
            "Return a book before issuing another."
        )

    loan_days = _get_setting('loan_period_days', 14)
    issue_date = date.today()
    due_date = issue_date + timedelta(days=loan_days)

    circulation_repository.create_issue(
        copy_id=copy_id,
        member_id=member_id,
        issued_by=issued_by,
        issue_date=issue_date.isoformat(),
        due_date=due_date.isoformat()
    )


def calculate_return_fines(issue_id, condition_at_return):
    """
    Preview what fines would be charged for a return, without committing anything.
    Returns dict with overdue_fine, damage_fine, total_fine, is_overdue, due_date.
    """
    issue = circulation_repository.get_active_issue(issue_id)
    if not issue:
        raise ValueError("No active issue found")

    return_date = date.today()
    raw_due = issue['due_date']
    due_date = date.fromisoformat(raw_due) if isinstance(raw_due, str) else raw_due

    fine_per_day = _get_setting('fine_per_day', 5.0)
    overdue_fine = 0
    is_overdue = return_date > due_date
    if is_overdue:
        overdue_fine = (return_date - due_date).days * fine_per_day

    original_condition = issue.get('copy_condition', 'Good')
    damage_fine = _calculate_damage_fine(original_condition, condition_at_return)

    return {
        'is_overdue': is_overdue,
        'due_date': due_date.isoformat(),
        'days_overdue': (return_date - due_date).days if is_overdue else 0,
        'overdue_fine': overdue_fine,
        'damage_fine': damage_fine,
        'total_fine': overdue_fine + damage_fine,
        'member_id': issue['member_id'],
        'book_title': issue['title'],
    }


def return_book(issue_id, condition_at_return, processed_by=1, notes='', fine_collected=False):
    """
    Process a book return.
    - If the book is overdue and fine_collected is False, raises OverdueFineRequired
      with the fine breakdown so the UI can prompt for payment confirmation.
    - If fine_collected is True (staff confirmed cash collected), processes return
      and marks any fine as Paid immediately.
    - Damage fines follow the same rule: block until confirmed.
    """
    issue = circulation_repository.get_active_issue(issue_id)
    if not issue:
        raise ValueError("No active issue found")

    return_date = date.today()
    raw_due = issue['due_date']
    due_date = date.fromisoformat(raw_due) if isinstance(raw_due, str) else raw_due

    fine_per_day = _get_setting('fine_per_day', 5.0)
    is_overdue = return_date > due_date
    overdue_fine = 0
    if is_overdue:
        overdue_fine = (return_date - due_date).days * fine_per_day

    original_condition = issue.get('copy_condition', 'Good')
    damage_fine = _calculate_damage_fine(original_condition, condition_at_return)
    total_fine = overdue_fine + damage_fine

    # Block return if any fine is due and not yet collected
    if total_fine > 0 and not fine_collected:
        raise OverdueFineRequired(
            overdue_fine=overdue_fine,
            damage_fine=damage_fine,
            total_fine=total_fine,
            days_overdue=(return_date - due_date).days if is_overdue else 0,
            due_date=due_date.isoformat(),
        )

    # Commit the return
    circulation_repository.create_return(
        issue_id=issue_id,
        return_date=return_date.isoformat(),
        condition_at_return=condition_at_return,
        processed_by=processed_by,
        copy_id=issue['copy_id'],
        notes=notes
    )

    return_id = circulation_repository.get_return_id_for_issue(issue_id)

    # Record fines — mark as Paid if staff collected cash
    fine_status = 'Paid' if fine_collected else 'Unpaid'

    if overdue_fine > 0 and return_id:
        circulation_repository.record_fine(
            return_id=return_id,
            member_id=issue['member_id'],
            fine_type='Overdue',
            amount=overdue_fine,
            status=fine_status,
            collected_by=processed_by if fine_collected else None
        )

    if damage_fine > 0 and return_id:
        circulation_repository.record_fine(
            return_id=return_id,
            member_id=issue['member_id'],
            fine_type='Damage',
            amount=damage_fine,
            status=fine_status,
            collected_by=processed_by if fine_collected else None
        )

    member_repository.notify_next_on_waitlist(issue['book_id'])

    return {
        'total_fine': total_fine,
        'overdue_fine': overdue_fine,
        'damage_fine': damage_fine,
        'fine_collected': fine_collected,
    }


class OverdueFineRequired(Exception):
    def __init__(self, overdue_fine, damage_fine, total_fine, days_overdue, due_date):
        self.overdue_fine = overdue_fine
        self.damage_fine = damage_fine
        self.total_fine = total_fine
        self.days_overdue = days_overdue
        self.due_date = due_date
        super().__init__(f"Fine of Rs {total_fine} must be collected before return")


def _calculate_damage_fine(original_condition, returned_condition):
    original_rank = _CONDITION_RANK.get(original_condition, 0)
    returned_rank = _CONDITION_RANK.get(returned_condition, 0)
    if returned_rank <= original_rank:
        return 0
    if returned_rank == 2:
        return _get_setting('damage_fine_poor', 150.0)
    if returned_rank == 1:
        return _get_setting('damage_fine_fair', 50.0)
    return 0
