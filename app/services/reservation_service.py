"""
Reservation agent — a member's claim on a title that is unavailable now.

Connected to circulation:
  • return  -> notify_next()      holds the freed copy for the front reserver
  • issue   -> check_issue_allowed()/fulfill_on_issue()  enforces reserver priority
  • renewal -> outstanding_demand()  blocks renewal while others are reserving
  • daily   -> expire_stale_reservations()  releases un-collected holds

Reservations are stored in the `waitlist` table via reservation_repository.
"""
from app.repositories import reservation_repository, circulation_repository
from app.repositories import member_repository, user_repository
from app.database import get_db


def _get_setting(key, default):
    val = user_repository.get_setting(key)
    if val is None:
        return default
    try:
        return type(default)(val)
    except (ValueError, TypeError):
        return default


class ReservationHold(ValueError):
    """Raised when an issue is blocked because the title is held for a reserver."""


# ── Member actions ────────────────────────────────────────────────

def reserve(book_id, member_id):
    """Place a reservation on an unavailable title."""
    db = get_db()
    book = db.execute(
        'SELECT id, title, available_copies FROM books WHERE id = ?', (book_id,)
    ).fetchone()
    if not book:
        raise ValueError("Book not found")

    member = member_repository.get_member_by_id(member_id)
    if not member:
        raise ValueError("Member not found")
    if member['status'] == 'Suspended':
        raise ValueError("Suspended members cannot reserve books. Clear outstanding dues first.")
    if member['status'] == 'Expired':
        raise ValueError("Your membership has expired. Renew it to reserve books.")

    if (book['available_copies'] or 0) > 0:
        raise ValueError("Copies of this book are available now — visit the library to borrow it.")

    if reservation_repository.get_active_for(book_id, member_id):
        raise ValueError("You already have an active reservation for this book.")

    already_issued = db.execute('''
        SELECT bi.id FROM book_issues bi
        JOIN copies c ON bi.copy_id = c.id
        WHERE c.book_id = ? AND bi.member_id = ? AND bi.status = 'Active'
    ''', (book_id, member_id)).fetchone()
    if already_issued:
        raise ValueError("You already have this book issued.")

    reservation_repository.create_or_reactivate(book_id, member_id)
    position = reservation_repository.queue_position(book_id, member_id)
    return {'message': 'Reservation placed', 'position': position, 'book_title': book['title']}


def cancel(reservation_id, member_id=None):
    """Cancel a reservation. If `member_id` is given, enforce ownership.
    Cancelling a held (Notified) reservation passes the copy to the next in line."""
    res = reservation_repository.get_reservation(reservation_id)
    if not res or (member_id is not None and res['member_id'] != member_id):
        raise ValueError("Reservation not found")
    if res['status'] not in ('Waiting', 'Notified'):
        raise ValueError("This reservation is no longer active")

    was_notified = res['status'] == 'Notified'
    reservation_repository.cancel(reservation_id)
    if was_notified:
        notify_next(res['book_id'])
    return {'message': 'Reservation cancelled'}


# ── Circulation hooks ─────────────────────────────────────────────

def notify_next(book_id):
    """Hold a now-available copy for the next reserver (front of the queue)."""
    hold_days = _get_setting('reservation_hold_days', 3)
    return reservation_repository.notify_next(book_id, hold_days)


def fulfill_on_issue(book_id, member_id):
    """Close a member's reservation when they are issued the book."""
    reservation_repository.mark_fulfilled(book_id, member_id)


def check_issue_allowed(book_id, member_id, allow_override=False):
    """Reserver priority: a copy that is held (Notified) for another member may
    not be issued to someone else. Overridable by staff at the desk."""
    if allow_override:
        return
    available = circulation_repository.get_available_copies_count(book_id)
    if reservation_repository.count_notified_for_others(book_id, member_id) >= available:
        raise ReservationHold(
            "This title is reserved for another member who has been notified to "
            "collect it. Fulfil or cancel that reservation first, or override."
        )


def outstanding_demand(book_id):
    """Number of members currently reserving this title (Waiting + Notified).
    Used by the renewal agent to block renewals while others are waiting."""
    return reservation_repository.count_active_demand(book_id)


# ── Automation ────────────────────────────────────────────────────

def expire_stale_reservations():
    """Release holds whose pickup window has lapsed and pass them down the queue.
    Runs unattended via the app before_request hook. Returns the number expired."""
    expired = reservation_repository.find_expired_notified()
    for r in expired:
        reservation_repository.expire(r['id'])
        user_repository.log_action(
            None, 'RESERVATION_EXPIRED', 'reservation', r['id'],
            f"Pickup window lapsed (member {r['member_id']}, book {r['book_id']})"
        )
        # The copy is still on the shelf — offer it to the next reserver.
        notify_next(r['book_id'])
    return len(expired)


# ── Read-through helpers ──────────────────────────────────────────

def get_member_reservations(member_id):
    return reservation_repository.get_member_reservations(member_id)


def get_book_queue(book_id):
    return reservation_repository.get_book_queue(book_id)


def get_all_active_reservations():
    return reservation_repository.get_all_active_reservations()
