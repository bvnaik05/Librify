"""
Paid membership — payment submission, manual verification, and the state a
member's portal is gated on.

Flow: a self-signup lands `approval_status='Pending'`. They sign in, are shown
the library's QR + fee, pay externally, and submit their UPI reference. That
creates a `membership_payments` row (Submitted). An admin verifies it from the
dashboard queue; on approval the membership activates for one period and the
member becomes Approved/Active. The same flow handles monthly renewals once a
membership has expired.
"""
from datetime import date, timedelta

from app.database import get_db
from app.repositories import user_repository
from app.services import library_service


class MembershipError(ValueError):
    """Payment/verification failure carrying an HTTP status for the route."""
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _latest_payment(db, member_id):
    return db.execute(
        'SELECT * FROM membership_payments WHERE member_id = ? '
        'ORDER BY submitted_at DESC, id DESC LIMIT 1',
        (member_id,)
    ).fetchone()


def _is_active(member):
    """Approved and the membership window hasn't lapsed."""
    if member['approval_status'] != 'Approved':
        return False
    expiry = member['membership_expiry']
    if not expiry:
        return False
    try:
        return date.fromisoformat(str(expiry)) >= date.today()
    except (ValueError, TypeError):
        return False


def membership_state(member):
    """One of: active | awaiting_verification | awaiting_payment | expired |
    rejected. Drives both the portal front-end routing and the API gate."""
    if member['approval_status'] == 'Rejected':
        return 'rejected'
    if _is_active(member):
        return 'active'

    db = get_db()
    latest = _latest_payment(db, member['id'])
    if latest and latest['status'] == 'Submitted':
        return 'awaiting_verification'

    # Approved once but the window lapsed → treat as a renewal payment.
    if member['approval_status'] == 'Approved':
        return 'expired'
    return 'awaiting_payment'


def is_active(member):
    return membership_state(member) == 'active'


def payment_view(member):
    """Payload for the member payment screen: current state + fee/QR config."""
    cfg = library_service.get_payment_config()
    lib = library_service.get_library()
    return {
        'state': membership_state(member),
        'fee': cfg['fee'],
        'period_days': cfg['period_days'],
        'payment_qr': cfg['payment_qr'],
        'library_name': lib['name'] if lib else None,
    }


def submit_payment(member_id, upi_ref):
    """Record a member's payment reference for manual verification. Rejects if a
    payment is already awaiting verification or the membership is already active."""
    db = get_db()
    member = db.execute('SELECT * FROM members WHERE id = ?', (member_id,)).fetchone()
    if not member:
        raise MembershipError('Member not found', 404)

    state = membership_state(member)
    if state == 'active':
        raise MembershipError('Your membership is already active', 409)
    if state == 'awaiting_verification':
        raise MembershipError('A payment is already awaiting verification', 409)

    upi_ref = (upi_ref or '').strip()
    if len(upi_ref) < 6:
        raise MembershipError('Please enter the UPI reference / transaction ID from your payment app')

    fee = library_service.get_membership_fee()
    period = library_service.get_membership_period_days()
    cur = db.execute(
        '''INSERT INTO membership_payments (member_id, amount, upi_ref, period_days, status)
           VALUES (?, ?, ?, ?, 'Submitted')''',
        (member_id, fee, upi_ref, period)
    )
    user_repository.log_action(None, 'MEMBERSHIP_PAYMENT_SUBMITTED', 'member', member_id,
                               f'₹{fee:.0f} · UPI ref {upi_ref}')
    db.commit()
    return {'payment_id': cur.lastrowid, 'state': membership_state(member)}


def verify_payment(member_id, admin_id, approve=True, note=None):
    """Admin decision on the member's pending payment.

    approve=True  → mark the payment Verified and activate the membership for one
                    period (start today, expiry today+period_days), setting the
                    member Approved/Active.
    approve=False → mark the payment Rejected; the member stays Pending so they
                    can retry with a corrected reference.
    """
    db = get_db()
    member = db.execute('SELECT * FROM members WHERE id = ?', (member_id,)).fetchone()
    if not member:
        raise MembershipError('Member not found', 404)

    payment = db.execute(
        "SELECT * FROM membership_payments WHERE member_id = ? AND status = 'Submitted' "
        "ORDER BY submitted_at DESC, id DESC LIMIT 1",
        (member_id,)
    ).fetchone()
    if not payment:
        raise MembershipError('No payment is awaiting verification for this member')

    if approve:
        start = date.today()
        expiry = start + timedelta(days=payment['period_days'])
        db.execute(
            "UPDATE membership_payments SET status = 'Verified', verified_by = ?, "
            "verified_at = datetime('now'), note = ? WHERE id = ?",
            (admin_id, note, payment['id'])
        )
        db.execute(
            "UPDATE members SET approval_status = 'Approved', status = 'Active', "
            "auto_suspended = 0, membership_start = ?, membership_expiry = ? WHERE id = ?",
            (start.isoformat(), expiry.isoformat(), member_id)
        )
        user_repository.log_action(
            admin_id, 'VERIFY_MEMBERSHIP_PAYMENT', 'member', member_id,
            f"Verified ₹{payment['amount']:.0f} (UPI {payment['upi_ref']}); "
            f"membership to {expiry.isoformat()}"
        )
        db.commit()
        return {'approved': True, 'membership_expiry': expiry.isoformat()}

    db.execute(
        "UPDATE membership_payments SET status = 'Rejected', verified_by = ?, "
        "verified_at = datetime('now'), note = ? WHERE id = ?",
        (admin_id, note, payment['id'])
    )
    user_repository.log_action(
        admin_id, 'REJECT_MEMBERSHIP_PAYMENT', 'member', member_id,
        f"Rejected payment (UPI {payment['upi_ref']})"
    )
    db.commit()
    return {'approved': False}


def pending_payments():
    """The admin verification queue: members with a Submitted payment, joined
    with the payment details, newest first."""
    db = get_db()
    return db.execute('''
        SELECT m.id AS member_id, m.member_code, m.first_name, m.last_name,
               m.email, m.phone,
               mp.id AS payment_id, mp.amount, mp.upi_ref, mp.period_days,
               mp.submitted_at
        FROM membership_payments mp
        JOIN members m ON m.id = mp.member_id
        WHERE mp.status = 'Submitted'
        ORDER BY mp.submitted_at DESC, mp.id DESC
    ''').fetchall()
