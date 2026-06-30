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

    unpaid = circulation_repository.get_unpaid_fines_for_member(member_id)
    if unpaid:
        total = sum(f['amount'] for f in unpaid)
        raise ValueError(f"Member has unpaid fines totalling ₹{total:.0f}. Settle all fines before issuing a new book.")

    active_count = circulation_repository.count_active_issues_for_member(member_id)
    if active_count >= 1:
        raise ValueError("Member already has a book issued. Return it before issuing another.")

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

    original_condition = issue['copy_condition'] if issue['copy_condition'] else 'Good'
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
    Blocks if the member has ANY unpaid fines (prior loans OR this return).
    When fine_collected=True, marks all prior unpaid fines as Paid and
    records new fines from this return as Paid too.
    """
    issue = circulation_repository.get_active_issue(issue_id)
    if not issue:
        raise ValueError("No active issue found")

    member_id = issue['member_id']
    return_date = date.today()
    raw_due = issue['due_date']
    due_date = date.fromisoformat(raw_due) if isinstance(raw_due, str) else raw_due

    fine_per_day = _get_setting('fine_per_day', 5.0)
    is_overdue = return_date > due_date
    days_overdue = (return_date - due_date).days if is_overdue else 0
    overdue_fine = days_overdue * fine_per_day if is_overdue else 0

    original_condition = issue['copy_condition'] if issue['copy_condition'] else 'Good'
    damage_fine = _calculate_damage_fine(original_condition, condition_at_return)
    current_fine = overdue_fine + damage_fine

    # Prior unpaid fines from previous loans
    prior_rows = circulation_repository.get_unpaid_fines_for_member(member_id)
    prior_fines = [dict(f) for f in prior_rows]
    prior_total = sum(f['amount'] for f in prior_fines)

    grand_total = prior_total + current_fine

    # Block if there is anything to collect and staff hasn't confirmed
    if grand_total > 0 and not fine_collected:
        raise OverdueFineRequired(
            overdue_fine=overdue_fine,
            damage_fine=damage_fine,
            total_fine=current_fine,
            days_overdue=days_overdue,
            due_date=due_date.isoformat(),
            prior_fines=prior_fines,
            prior_total=prior_total,
            grand_total=grand_total,
        )

    # Mark all prior unpaid fines as Paid
    if prior_fines:
        circulation_repository.mark_all_unpaid_fines_paid(member_id, processed_by)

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

    # Record new fines from this return (always Paid since staff confirmed)
    fine_status = 'Paid' if fine_collected else 'Unpaid'
    if overdue_fine > 0 and return_id:
        circulation_repository.record_fine(
            return_id=return_id,
            member_id=member_id,
            fine_type='Overdue',
            amount=overdue_fine,
            status=fine_status,
            collected_by=processed_by if fine_collected else None
        )
    if damage_fine > 0 and return_id:
        circulation_repository.record_fine(
            return_id=return_id,
            member_id=member_id,
            fine_type='Damage',
            amount=damage_fine,
            status=fine_status,
            collected_by=processed_by if fine_collected else None
        )

    member_repository.notify_next_on_waitlist(issue['book_id'])

    return {
        'total_fine': grand_total,
        'prior_total': prior_total,
        'overdue_fine': overdue_fine,
        'damage_fine': damage_fine,
        'fine_collected': fine_collected,
    }


class OverdueFineRequired(Exception):
    def __init__(self, overdue_fine, damage_fine, total_fine, days_overdue, due_date,
                 prior_fines=None, prior_total=0, grand_total=None):
        self.overdue_fine = overdue_fine
        self.damage_fine = damage_fine
        self.total_fine = total_fine
        self.days_overdue = days_overdue
        self.due_date = due_date
        self.prior_fines = prior_fines or []
        self.prior_total = prior_total
        self.grand_total = grand_total if grand_total is not None else total_fine
        super().__init__(f"Outstanding fines of ₹{self.grand_total:.0f} must be cleared before return")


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
