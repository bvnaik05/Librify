from app.database import get_db


def get_pending_members():
    """Self-service signups awaiting librarian approval, newest first."""
    db = get_db()
    return db.execute('''
        SELECT id, member_code, first_name, last_name, email, phone, created_at
        FROM members WHERE approval_status = 'Pending'
        ORDER BY created_at DESC, id DESC
    ''').fetchall()


def count_pending_members():
    db = get_db()
    return db.execute(
        "SELECT COUNT(*) AS c FROM members WHERE approval_status = 'Pending'"
    ).fetchone()['c']


def set_approval_status(member_id, status):
    """Set a member's approval_status; returns True if a Pending row changed."""
    db = get_db()
    changed = db.execute(
        "UPDATE members SET approval_status = ? WHERE id = ? AND approval_status = 'Pending'",
        (status, member_id)
    ).rowcount
    db.commit()
    return changed > 0


def sync_expired_statuses():
    """Reconcile membership status with the expiry date.

    Active → Expired once the membership lapses, and Expired → Active again
    if it was renewed (expiry back in the future). 'Suspended' is a manual
    admin state and is never touched here. Returns the number of rows changed.
    """
    db = get_db()
    changed = db.execute('''
        UPDATE members SET status = 'Expired'
        WHERE status = 'Active' AND membership_expiry < date('now')
    ''').rowcount
    changed += db.execute('''
        UPDATE members SET status = 'Active'
        WHERE status = 'Expired' AND membership_expiry >= date('now')
    ''').rowcount
    if changed:
        db.commit()
    return changed


def find_members_to_auto_suspend(threshold_days):
    """Members who have crossed the overdue threshold and should be suspended.

    Targets Active/Expired members (never re-touches an already-Suspended one)
    who hold at least one active loan that is `threshold_days` or more overdue.
    """
    db = get_db()
    return db.execute('''
        SELECT DISTINCT m.id, m.member_code, m.first_name, m.last_name,
               MAX(CAST(julianday('now') - julianday(bi.due_date) AS INTEGER)) AS days_overdue
        FROM members m
        JOIN book_issues bi ON bi.member_id = m.id
        WHERE m.status IN ('Active', 'Expired')
          AND m.auto_suspended = 0
          AND bi.status = 'Active'
          AND julianday('now') - julianday(bi.due_date) >= ?
        GROUP BY m.id
    ''', (threshold_days,)).fetchall()


def find_members_to_auto_reinstate(threshold_days):
    """Auto-suspended members whose escalation cause has been resolved:
    no loan is still past the threshold AND no unpaid fines remain."""
    db = get_db()
    return db.execute('''
        SELECT m.id, m.member_code, m.first_name, m.last_name
        FROM members m
        WHERE m.auto_suspended = 1
          AND m.status = 'Suspended'
          AND NOT EXISTS (
              SELECT 1 FROM book_issues bi
              WHERE bi.member_id = m.id AND bi.status = 'Active'
                AND julianday('now') - julianday(bi.due_date) >= ?
          )
          AND NOT EXISTS (
              SELECT 1 FROM fines f
              WHERE f.member_id = m.id AND f.status = 'Unpaid'
          )
    ''', (threshold_days,)).fetchall()


def set_auto_suspended(member_ids):
    if not member_ids:
        return
    db = get_db()
    placeholders = ','.join('?' * len(member_ids))
    db.execute(
        f"UPDATE members SET status = 'Suspended', auto_suspended = 1 "
        f"WHERE id IN ({placeholders})",
        tuple(member_ids)
    )
    db.commit()


def clear_auto_suspended(member_ids):
    if not member_ids:
        return
    db = get_db()
    placeholders = ','.join('?' * len(member_ids))
    db.execute(
        f"UPDATE members SET status = 'Active', auto_suspended = 0 "
        f"WHERE id IN ({placeholders})",
        tuple(member_ids)
    )
    db.commit()


def get_all_members():
    db = get_db()
    return db.execute('''
        SELECT id, member_code, first_name, last_name,
               email, phone, membership_start,
               membership_expiry, status
        FROM members
        ORDER BY first_name
    ''').fetchall()

def add_member(member_code, first_name, last_name,
               email, phone, membership_start, membership_expiry):
    db = get_db()
    # created_at is set explicitly so desk-registered members carry the same
    # timestamp self-signups do — otherwise it lands NULL and the pending /
    # newest-first orderings that lean on created_at treat them inconsistently.
    db.execute('''
        INSERT INTO members
        (member_code, first_name, last_name, email,
         phone, membership_start, membership_expiry, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))
    ''', (member_code, first_name, last_name,
          email, phone, membership_start, membership_expiry))
    db.commit()

def get_member_by_id(member_id):
    db = get_db()
    return db.execute(
        'SELECT * FROM members WHERE id = ?', 
        (member_id,)
    ).fetchone()


def get_member_history(member_id):
    db = get_db()
    return db.execute('''
        SELECT bi.id, bi.issue_date, bi.due_date,
               bi.status, b.title, b.isbn,
               br.return_date, br.condition_at_return,
               COALESCE(SUM(f.amount), 0)                        AS fine_amount,
               COALESCE(SUM(CASE WHEN f.status='Unpaid' THEN f.amount END), 0) AS fine_unpaid,
               COALESCE(SUM(CASE WHEN f.status='Paid'   THEN f.amount END), 0) AS fine_paid,
               CASE WHEN COUNT(f.id) = 0 THEN NULL
                    WHEN SUM(CASE WHEN f.status='Unpaid' THEN 1 END) > 0 THEN 'Unpaid'
                    ELSE 'Paid' END                              AS fine_status
        FROM book_issues bi
        JOIN copies c ON bi.copy_id = c.id
        JOIN books b ON c.book_id = b.id
        LEFT JOIN book_returns br ON br.issue_id = bi.id
        LEFT JOIN fines f ON f.return_id = br.id
        WHERE bi.member_id = ?
        GROUP BY bi.id
        ORDER BY bi.issue_date DESC
    ''', (member_id,)).fetchall()


# Reservation storage now lives in app/repositories/reservation_repository.py.