"""
Storage layer for the book reservation system.

Reservations live in the `waitlist` table (name kept for data continuity).
Lifecycle: Waiting -> Notified -> Fulfilled | Cancelled | Expired.
"""
from app.database import get_db

ACTIVE = ('Waiting', 'Notified')


def get_reservation(reservation_id):
    db = get_db()
    return db.execute('SELECT * FROM waitlist WHERE id = ?', (reservation_id,)).fetchone()


def get_active_for(book_id, member_id):
    """The member's current (Waiting/Notified) reservation for a book, if any."""
    db = get_db()
    return db.execute(
        "SELECT * FROM waitlist WHERE book_id = ? AND member_id = ? "
        "AND status IN ('Waiting', 'Notified')",
        (book_id, member_id)
    ).fetchone()


def create_or_reactivate(book_id, member_id):
    """Place a reservation. Reactivates a prior terminal row (respecting the
    UNIQUE(book_id, member_id) constraint) rather than inserting a duplicate."""
    db = get_db()
    existing = db.execute(
        'SELECT id FROM waitlist WHERE book_id = ? AND member_id = ?',
        (book_id, member_id)
    ).fetchone()
    if existing:
        db.execute(
            "UPDATE waitlist SET status = 'Waiting', requested_date = date('now'), "
            "notified_date = NULL, expiry_date = NULL WHERE id = ?",
            (existing['id'],)
        )
    else:
        db.execute(
            "INSERT INTO waitlist (book_id, member_id, requested_date, status) "
            "VALUES (?, ?, date('now'), 'Waiting')",
            (book_id, member_id)
        )
    db.commit()


def count_active_demand(book_id):
    """How many members currently hold this title (Waiting + Notified).
    This is the 'reservations outstanding' signal used to gate renewals."""
    db = get_db()
    return db.execute(
        "SELECT COUNT(*) AS c FROM waitlist WHERE book_id = ? AND status IN ('Waiting', 'Notified')",
        (book_id,)
    ).fetchone()['c']


def count_notified_for_others(book_id, member_id):
    """Copies currently held (Notified) for members OTHER than this one — used to
    enforce reservation priority when issuing."""
    db = get_db()
    return db.execute(
        "SELECT COUNT(*) AS c FROM waitlist "
        "WHERE book_id = ? AND status = 'Notified' AND member_id != ?",
        (book_id, member_id)
    ).fetchone()['c']


def queue_position(book_id, member_id):
    """1-based position of the member in the active queue for a book (0 if none)."""
    db = get_db()
    row = db.execute(
        "SELECT COUNT(*) AS pos FROM waitlist w "
        "JOIN waitlist me ON me.book_id = w.book_id AND me.member_id = ? "
        "WHERE w.book_id = ? AND w.status IN ('Waiting', 'Notified') "
        "AND me.status IN ('Waiting', 'Notified') "
        "AND (w.requested_date < me.requested_date "
        "     OR (w.requested_date = me.requested_date AND w.id <= me.id))",
        (member_id, book_id)
    ).fetchone()
    return row['pos'] if row else 0


def notify_next(book_id, hold_days):
    """Hold a now-available copy for the front reserver: front Waiting -> Notified
    with a pickup deadline. Returns the notified row, or None if queue empty."""
    db = get_db()
    nxt = db.execute(
        "SELECT * FROM waitlist WHERE book_id = ? AND status = 'Waiting' "
        "ORDER BY requested_date ASC, id ASC LIMIT 1",
        (book_id,)
    ).fetchone()
    if not nxt:
        return None
    db.execute(
        "UPDATE waitlist SET status = 'Notified', notified_date = date('now'), "
        "expiry_date = date('now', ?) WHERE id = ?",
        (f'+{int(hold_days)} days', nxt['id'])
    )
    db.commit()
    return get_reservation(nxt['id'])


def mark_fulfilled(book_id, member_id):
    """Close out a member's active reservation once they receive the book."""
    db = get_db()
    db.execute(
        "UPDATE waitlist SET status = 'Fulfilled' "
        "WHERE book_id = ? AND member_id = ? AND status IN ('Waiting', 'Notified')",
        (book_id, member_id)
    )
    db.commit()


def cancel(reservation_id):
    db = get_db()
    db.execute(
        "UPDATE waitlist SET status = 'Cancelled' WHERE id = ?", (reservation_id,)
    )
    db.commit()


def expire(reservation_id):
    db = get_db()
    db.execute(
        "UPDATE waitlist SET status = 'Expired' WHERE id = ?", (reservation_id,)
    )
    db.commit()


def find_expired_notified():
    """Notified reservations whose pickup window has passed."""
    db = get_db()
    return db.execute(
        "SELECT * FROM waitlist WHERE status = 'Notified' "
        "AND expiry_date IS NOT NULL AND expiry_date < date('now')"
    ).fetchall()


def get_member_reservations(member_id):
    """A member's reservations with live queue position and availability."""
    db = get_db()
    return db.execute('''
        SELECT w.id, w.requested_date, w.status, w.notified_date, w.expiry_date,
               b.id AS book_id, b.title, b.author, b.available_copies,
               (SELECT COUNT(*) FROM waitlist w2
                  WHERE w2.book_id = w.book_id
                    AND w2.status IN ('Waiting', 'Notified')
                    AND (w2.requested_date < w.requested_date
                         OR (w2.requested_date = w.requested_date AND w2.id <= w.id))
               ) AS position
        FROM waitlist w JOIN books b ON w.book_id = b.id
        WHERE w.member_id = ?
        ORDER BY (w.status IN ('Waiting','Notified')) DESC, w.requested_date DESC
    ''', (member_id,)).fetchall()


def get_book_queue(book_id):
    """Ordered active queue for a single title (admin view)."""
    db = get_db()
    return db.execute('''
        SELECT w.id, w.requested_date, w.status, w.notified_date, w.expiry_date,
               m.id AS member_id, m.first_name, m.last_name, m.member_code, m.phone
        FROM waitlist w JOIN members m ON w.member_id = m.id
        WHERE w.book_id = ? AND w.status IN ('Waiting', 'Notified')
        ORDER BY w.requested_date ASC, w.id ASC
    ''', (book_id,)).fetchall()


def get_all_active_reservations():
    """Every outstanding reservation across the library (admin overview)."""
    db = get_db()
    return db.execute('''
        SELECT w.id, w.requested_date, w.status, w.notified_date, w.expiry_date,
               b.id AS book_id, b.title, b.available_copies,
               m.id AS member_id, m.first_name, m.last_name, m.member_code, m.phone
        FROM waitlist w
        JOIN books b ON w.book_id = b.id
        JOIN members m ON w.member_id = m.id
        WHERE w.status IN ('Waiting', 'Notified')
        ORDER BY b.title ASC, w.requested_date ASC
    ''').fetchall()
