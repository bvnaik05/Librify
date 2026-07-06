"""
Paid membership — payment, activation, and the state a member's portal is gated
on. Two payment paths lead to the same activation:

  • Razorpay (when configured): the member pays via Checkout; the callback
    signature is verified server-side (`confirm_razorpay`) and the membership
    activates automatically — no admin involvement.
  • Manual QR fallback (no Razorpay keys): the member pays the library's QR and
    submits a UPI reference (`submit_payment`); an admin verifies it from the
    dashboard queue (`verify_payment`).

Either way a self-signup starts `approval_status='Pending'` and only becomes
Approved/Active for one period once a payment is confirmed. The same flow
handles monthly renewals once a membership has expired.
"""
from datetime import date, timedelta

from flask import current_app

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
    # Only a *manual* submission sits in the human-verification state. A Razorpay
    # row is 'Created' (order made, not yet paid → still awaiting_payment) until
    # its callback is verified and it flips straight to activating the member.
    if latest and latest['status'] == 'Submitted' and latest['provider'] == 'manual':
        return 'awaiting_verification'

    # Approved once but the window lapsed → treat as a renewal payment.
    if member['approval_status'] == 'Approved':
        return 'expired'
    return 'awaiting_payment'


def is_active(member):
    return membership_state(member) == 'active'


def payment_view(member):
    """Payload for the member payment screen: current state + fee/QR config, and
    whether Razorpay Checkout is available (its key id is public, used to open
    the widget). When Razorpay is on, the screen uses it instead of the manual
    QR + reference flow."""
    from app.services import razorpay_service
    cfg = library_service.get_payment_config()
    lib = library_service.get_library()
    rzp = razorpay_service.is_enabled()
    return {
        'state': membership_state(member),
        'fee': cfg['fee'],
        'period_days': cfg['period_days'],
        'payment_qr': cfg['payment_qr'],
        'library_name': lib['name'] if lib else None,
        'razorpay': rzp,
        'razorpay_key_id': current_app.config.get('RAZORPAY_KEY_ID', '') if rzp else '',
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


def _activate_membership(db, member_id, period_days):
    """Set a member Approved/Active with a fresh membership window. Shared by
    manual verification and Razorpay confirmation. Returns the new expiry date.
    Does not commit — the caller commits after also updating the payment row."""
    start = date.today()
    expiry = start + timedelta(days=period_days)
    db.execute(
        "UPDATE members SET approval_status = 'Approved', status = 'Active', "
        "auto_suspended = 0, membership_start = ?, membership_expiry = ? WHERE id = ?",
        (start.isoformat(), expiry.isoformat(), member_id)
    )
    return expiry


def verify_payment(member_id, admin_id, approve=True, note=None):
    """Admin decision on a member's *manual* pending payment.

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
        "AND provider = 'manual' ORDER BY submitted_at DESC, id DESC LIMIT 1",
        (member_id,)
    ).fetchone()
    if not payment:
        raise MembershipError('No payment is awaiting verification for this member')

    if approve:
        expiry = _activate_membership(db, member_id, payment['period_days'])
        db.execute(
            "UPDATE membership_payments SET status = 'Verified', verified_by = ?, "
            "verified_at = datetime('now'), note = ? WHERE id = ?",
            (admin_id, note, payment['id'])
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
    """The admin verification queue: members with a *manual* Submitted payment.
    Razorpay payments auto-verify and never appear here."""
    db = get_db()
    return db.execute('''
        SELECT m.id AS member_id, m.member_code, m.first_name, m.last_name,
               m.email, m.phone,
               mp.id AS payment_id, mp.amount, mp.upi_ref, mp.period_days,
               mp.submitted_at
        FROM membership_payments mp
        JOIN members m ON m.id = mp.member_id
        WHERE mp.status = 'Submitted' AND mp.provider = 'manual'
        ORDER BY mp.submitted_at DESC, mp.id DESC
    ''').fetchall()


# ── Razorpay (automatic, no manual verification) ────────────────────────────

def create_order(member_id):
    """Create a Razorpay order for the membership fee and stash a 'Created'
    payment row. Returns the params the client needs to open Checkout."""
    from app.services import razorpay_service
    if not razorpay_service.is_enabled():
        raise MembershipError('Online payment is not available', 503)

    db = get_db()
    member = db.execute('SELECT * FROM members WHERE id = ?', (member_id,)).fetchone()
    if not member:
        raise MembershipError('Member not found', 404)
    if membership_state(member) == 'active':
        raise MembershipError('Your membership is already active', 409)

    fee = library_service.get_membership_fee()
    period = library_service.get_membership_period_days()
    try:
        order = razorpay_service.create_order(
            fee, receipt=f'mem-{member_id}',
            notes={'member_id': str(member_id), 'member_code': member['member_code']})
    except razorpay_service.RazorpayError as e:
        raise MembershipError(str(e), 502)

    # upi_ref is NOT NULL; seed it with the order id (replaced by the payment id
    # once the payment is confirmed).
    db.execute(
        '''INSERT INTO membership_payments
             (member_id, amount, upi_ref, period_days, status, provider, razorpay_order_id)
           VALUES (?, ?, ?, ?, 'Created', 'razorpay', ?)''',
        (member_id, fee, order['id'], period, order['id'])
    )
    db.commit()
    return {
        'order_id': order['id'],
        'amount': order['amount'],          # paise, echoes to Checkout
        'currency': order.get('currency', 'INR'),
        'key_id': current_app.config.get('RAZORPAY_KEY_ID', ''),
        'fee': fee,
        'name': member['first_name'] + ' ' + member['last_name'],
        'email': member['email'],
    }


def confirm_razorpay(member_id, order_id, payment_id, signature):
    """Verify a Razorpay Checkout callback and, if authentic, activate the
    membership immediately — this IS the verification (no admin step)."""
    from app.services import razorpay_service
    if not razorpay_service.verify_signature(order_id, payment_id, signature):
        raise MembershipError('Payment could not be verified', 400)

    db = get_db()
    payment = db.execute(
        "SELECT * FROM membership_payments WHERE member_id = ? AND razorpay_order_id = ? "
        "AND provider = 'razorpay'",
        (member_id, order_id)
    ).fetchone()
    if not payment:
        raise MembershipError('No matching payment order found', 404)
    if payment['status'] == 'Verified':
        return {'ok': True, 'already': True}   # idempotent — callback replayed

    expiry = _activate_membership(db, member_id, payment['period_days'])
    db.execute(
        "UPDATE membership_payments SET status = 'Verified', razorpay_payment_id = ?, "
        "upi_ref = ?, verified_at = datetime('now') WHERE id = ?",
        (payment_id, payment_id, payment['id'])
    )
    user_repository.log_action(
        None, 'RAZORPAY_PAYMENT_VERIFIED', 'member', member_id,
        f"₹{payment['amount']:.0f} via Razorpay ({payment_id}); membership to {expiry.isoformat()}"
    )
    db.commit()
    return {'ok': True, 'membership_expiry': expiry.isoformat()}
