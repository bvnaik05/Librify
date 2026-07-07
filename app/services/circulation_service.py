from app.repositories import circulation_repository, member_repository, user_repository
from app.services import reservation_service
from app.database import get_db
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


def issue_book(copy_id, member_id, issued_by=1, allow_override=False):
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

    max_books = _get_setting('max_books_per_member', 3)
    active_count = circulation_repository.count_active_issues_for_member(member_id)
    if active_count >= max_books:
        raise ValueError(
            f"Member has reached the borrowing limit of {max_books} "
            f"book{'s' if max_books != 1 else ''}. Return a book before issuing another."
        )

    # Reserver priority — a copy that is held (Notified) for another member is
    # not up for grabs unless staff overrides at the desk.
    book_id = circulation_repository.get_book_id_for_copy(copy_id)
    reservation_service.check_issue_allowed(book_id, member_id, allow_override=allow_override)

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

    # If this member was reserving the book, close their reservation now.
    reservation_service.fulfill_on_issue(book_id, member_id)


def run_fine_escalation():
    """The escalation agent. Runs unattended (see the app before_request hook):

      • Suspends any member whose loan has been overdue >= overdue_suspend_days.
      • Reinstates members it previously suspended once their overdue loans are
        returned and all fines are settled.

    Both actions are recorded in the audit log as system actions so staff have a
    trail without having to chase anyone manually. Returns a summary dict.
    """
    threshold = _get_setting('overdue_suspend_days', 40)

    to_suspend = member_repository.find_members_to_auto_suspend(threshold)
    if to_suspend:
        member_repository.set_auto_suspended([m['id'] for m in to_suspend])
        for m in to_suspend:
            user_repository.log_action(
                None, 'AUTO_SUSPEND', 'member', m['id'],
                f"Auto-suspended {m['first_name']} {m['last_name']} ({m['member_code']}) "
                f"— {m['days_overdue']} days overdue (threshold {threshold})"
            )

    to_reinstate = member_repository.find_members_to_auto_reinstate(threshold)
    if to_reinstate:
        member_repository.clear_auto_suspended([m['id'] for m in to_reinstate])
        for m in to_reinstate:
            user_repository.log_action(
                None, 'AUTO_REINSTATE', 'member', m['id'],
                f"Auto-reinstated {m['first_name']} {m['last_name']} ({m['member_code']}) "
                f"— overdue cleared and fines settled"
            )

    return {
        'suspended': len(to_suspend),
        'reinstated': len(to_reinstate),
        'threshold': threshold,
    }


class RenewalNotAllowed(ValueError):
    """Raised when a loan cannot be renewed. Carries a machine-readable reason."""
    def __init__(self, message, reason):
        super().__init__(message)
        self.reason = reason


def check_renewal_eligibility(issue_id, allow_override=False):
    """
    The renewal agent's decision engine — shared by the member portal and the
    admin desk. Evaluates a single active loan against the library's rules and
    returns a structured verdict WITHOUT changing anything.

    Rules (in priority order):
      1. The loan must exist and still be active.
      2. Unpaid fines block renewal — never waived, never overridable.
      3. Self-service renewal is only allowed on the due date itself — not
         before, not after (member must visit the desk in either case).
      4. A book with unmet holds/reservations cannot be renewed.
      5. The renewal cap (max_renewals) must not be exhausted.

    `allow_override=True` (admin at the desk) relaxes rules 3–5 but never rule 2.
    """
    issue = circulation_repository.get_active_issue(issue_id)
    if not issue:
        return {'eligible': False, 'reason': 'not_active',
                'message': 'No active loan found for this record.'}

    member_id = issue['member_id']
    book_id = issue['book_id']
    raw_due = issue['due_date']
    due_date = date.fromisoformat(raw_due) if isinstance(raw_due, str) else raw_due
    today = date.today()

    renewals_used = issue['renewal_count'] or 0
    max_renewals = _get_setting('max_renewals', 2)
    loan_days = _get_setting('loan_period_days', 14)
    # Renewals extend from the current due date so renewing early is never a penalty.
    new_due_date = due_date + timedelta(days=loan_days)

    base = {
        'issue_id': issue_id,
        'book_title': issue['title'],
        'current_due_date': due_date.isoformat(),
        'proposed_due_date': new_due_date.isoformat(),
        'renewals_used': renewals_used,
        'max_renewals': max_renewals,
        'renewals_remaining': max(0, max_renewals - renewals_used),
    }

    def deny(reason, message):
        return {**base, 'eligible': False, 'reason': reason, 'message': message}

    # 2. Unpaid fines — hard block, applies even to admin override.
    unpaid = circulation_repository.get_unpaid_fines_for_member(member_id)
    if unpaid:
        total = sum(f['amount'] for f in unpaid)
        return deny('unpaid_fines',
                    f"Outstanding fines of ₹{total:.0f} must be cleared before renewing.")

    # 3. Self-service renewal is only allowed on the due date — overridable at the desk.
    if today > due_date and not allow_override:
        overdue_days = (today - due_date).days
        return deny('overdue',
                    f"This loan is {overdue_days} day{'s' if overdue_days != 1 else ''} "
                    f"overdue and cannot be renewed online. Please return it at the library.")

    if today < due_date and not allow_override:
        days_early = (due_date - today).days
        return deny('too_early',
                    f"This loan isn't due for {days_early} more day{'s' if days_early != 1 else ''}. "
                    f"Self-service renewal opens on the due date ({due_date.isoformat()}).")

    # 4. Reservations — another member is waiting on this title. Overridable at the desk.
    holds = reservation_service.outstanding_demand(book_id)
    available = circulation_repository.get_available_copies_count(book_id)
    if holds > available and not allow_override:
        return deny('on_hold',
                    "Another member has reserved this book, so it cannot be renewed. "
                    "Please return it by the due date.")

    # 5. Renewal cap — overridable at the desk.
    if renewals_used >= max_renewals and not allow_override:
        return deny('limit_reached',
                    f"You have reached the renewal limit of {max_renewals}. "
                    "Please return the book to the circulation desk.")

    return {**base, 'eligible': True, 'reason': 'ok',
            'message': f"Eligible for renewal until {new_due_date.isoformat()}."}


def renew_book(issue_id, allow_override=False):
    """
    Execute a renewal after the agent confirms eligibility.
    Raises RenewalNotAllowed (a ValueError) with a reason if blocked, so callers
    can surface a clear message. Returns the renewal summary on success.
    """
    verdict = check_renewal_eligibility(issue_id, allow_override=allow_override)
    if not verdict['eligible']:
        raise RenewalNotAllowed(verdict['message'], verdict['reason'])

    circulation_repository.renew_issue(issue_id, verdict['proposed_due_date'])

    return {
        'message': 'Loan renewed successfully.',
        'new_due_date': verdict['proposed_due_date'],
        'previous_due_date': verdict['current_due_date'],
        'renewals_used': verdict['renewals_used'] + 1,
        'max_renewals': verdict['max_renewals'],
        'renewals_remaining': max(0, verdict['max_renewals'] - verdict['renewals_used'] - 1),
        'overridden': allow_override,
    }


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

    from app.services import fine_credit_service

    # Prior unpaid fines from previous loans, at their remaining payable
    # (a fine may already be part-waived by earlier voucher credit).
    prior_rows = circulation_repository.get_unpaid_fines_for_member(member_id)
    prior_fines = [dict(f) for f in prior_rows]
    prior_total = round(sum(f['payable'] for f in prior_fines), 2)

    # Wordplay waiver wallet — coupon-style credit that shrinks the bill.
    wallet = fine_credit_service.wallet_balance(member_id)
    gross_total = round(prior_total + current_fine, 2)
    waiver_applied = round(min(wallet, gross_total), 2)
    grand_total = round(gross_total - waiver_applied, 2)   # what must be collected

    # Block only if money still has to change hands and staff hasn't confirmed.
    # When credit covers it entirely, there's nothing to collect, so proceed.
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
            waiver_applied=waiver_applied,
        )

    # Spend wallet credit on the prior unpaid rows first (partial → 'waived',
    # full → 'Waived'); then collect whatever payable remains on them.
    if prior_fines and wallet > 0:
        fine_credit_service.apply_member_credit(member_id)
    if circulation_repository.get_unpaid_fines_for_member(member_id):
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

    # Record this return's fines, applying any leftover wallet credit to them.
    # A fully-covered fine is booked 'Waived'; otherwise the remainder is
    # 'Paid' (staff confirmed) — the block above guarantees no uncovered
    # remainder slips through as 'Unpaid'.
    wallet_left = fine_credit_service.wallet_balance(member_id)
    fine_status = 'Paid' if fine_collected else 'Unpaid'
    for ftype, famt in (('Overdue', overdue_fine), ('Damage', damage_fine)):
        if famt <= 0 or not return_id:
            continue
        w = round(min(wallet_left, famt), 2)
        wallet_left = round(wallet_left - w, 2)
        fine_id = circulation_repository.record_fine(
            return_id=return_id,
            member_id=member_id,
            fine_type=ftype,
            amount=famt,
            status=fine_status,
            collected_by=processed_by if (fine_collected and w < famt) else None,
            waived=w,
        )
        if w > 0:
            fine_credit_service.spend(member_id, w, fine_id=fine_id, note='Return-desk waiver')
            get_db().commit()

    # Hold the freed copy for the next reserver in the queue, if any.
    reservation_service.notify_next(issue['book_id'])

    return {
        'total_fine': grand_total,
        'gross_total': gross_total,
        'waiver_applied': waiver_applied,
        'prior_total': prior_total,
        'overdue_fine': overdue_fine,
        'damage_fine': damage_fine,
        'fine_collected': fine_collected,
    }


class OverdueFineRequired(Exception):
    def __init__(self, overdue_fine, damage_fine, total_fine, days_overdue, due_date,
                 prior_fines=None, prior_total=0, grand_total=None, waiver_applied=0):
        self.overdue_fine = overdue_fine
        self.damage_fine = damage_fine
        self.total_fine = total_fine
        self.days_overdue = days_overdue
        self.due_date = due_date
        self.prior_fines = prior_fines or []
        self.prior_total = prior_total
        self.grand_total = grand_total if grand_total is not None else total_fine
        # Wordplay waiver credit already netted off grand_total; surfaced so the
        # desk can show "₹X covered by member credit".
        self.waiver_applied = waiver_applied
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
