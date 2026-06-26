from app.database import get_db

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
    db.execute('''
        INSERT INTO members 
        (member_code, first_name, last_name, email, 
         phone, membership_start, membership_expiry)
        VALUES (?, ?, ?, ?, ?, ?, ?)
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


def add_to_waitlist(book_id, member_id):
    db = get_db()
    existing = db.execute('''
        SELECT id FROM waitlist 
        WHERE book_id = ? AND member_id = ? AND status = 'Waiting'
    ''', (book_id, member_id)).fetchone()
    if existing:
        raise ValueError("Member is already on waitlist for this book")
    db.execute('''
        INSERT INTO waitlist (book_id, member_id, requested_date, status)
        VALUES (?, ?, date('now'), 'Waiting')
    ''', (book_id, member_id))
    db.commit()

def get_waitlist_for_book(book_id):
    db = get_db()
    return db.execute('''
        SELECT w.id, w.requested_date, w.status,
               m.first_name, m.last_name, m.member_code, m.phone
        FROM waitlist w
        JOIN members m ON w.member_id = m.id
        WHERE w.book_id = ?
        ORDER BY w.requested_date ASC
    ''', (book_id,)).fetchall()

def get_member_waitlist(member_id):
    db = get_db()
    return db.execute('''
        SELECT w.id, w.requested_date, w.status,
               b.title, b.isbn, b.available_copies
        FROM waitlist w
        JOIN books b ON w.book_id = b.id
        WHERE w.member_id = ?
        ORDER BY w.requested_date DESC
    ''', (member_id,)).fetchall()

def notify_next_on_waitlist(book_id):
    db = get_db()
    next_in_line = db.execute('''
        SELECT id FROM waitlist
        WHERE book_id = ? AND status = 'Waiting'
        ORDER BY requested_date ASC
        LIMIT 1
    ''', (book_id,)).fetchone()
    if next_in_line:
        db.execute(
            "UPDATE waitlist SET status = 'Notified' WHERE id = ?",
            (next_in_line['id'],)
        )
        db.commit()
        return True
    return False