from app.database import get_db
from datetime import date

def get_available_copies(book_id):
    db = get_db()
    return db.execute('''
        SELECT id, condition, location 
        FROM copies 
        WHERE book_id = ? AND status = 'Available'
    ''', (book_id,)).fetchall()

def create_issue(copy_id, member_id, issued_by, issue_date, due_date):
    db = get_db()
    db.execute('''
        INSERT INTO book_issues 
        (copy_id, member_id, issued_by, issue_date, due_date)
        VALUES (?, ?, ?, ?, ?)
    ''', (copy_id, member_id, issued_by, issue_date, due_date))
    db.execute(
        "UPDATE copies SET status = 'Issued' WHERE id = ?", 
        (copy_id,)
    )
    db.execute('''
        UPDATE books SET available_copies = available_copies - 1
        WHERE id = (SELECT book_id FROM copies WHERE id = ?)
    ''', (copy_id,))
    db.commit()

def get_active_issue(issue_id):
    db = get_db()
    return db.execute('''
        SELECT bi.*, m.first_name, m.last_name, m.id as member_id,
               b.title, b.id as book_id,
               c.condition as copy_condition
        FROM book_issues bi
        JOIN members m ON bi.member_id = m.id
        JOIN copies c ON bi.copy_id = c.id
        JOIN books b ON c.book_id = b.id
        WHERE bi.id = ? AND bi.status = 'Active'
    ''', (issue_id,)).fetchone()


def count_active_issues_for_member(member_id):
    db = get_db()
    result = db.execute(
        "SELECT COUNT(*) as count FROM book_issues WHERE member_id = ? AND status = 'Active'",
        (member_id,)
    ).fetchone()
    return result['count'] if result else 0

def create_return(issue_id, return_date, condition_at_return, 
                  processed_by, copy_id, notes=''):
    db = get_db()
    db.execute('''
        INSERT INTO book_returns 
        (issue_id, return_date, condition_at_return, processed_by, notes)
        VALUES (?, ?, ?, ?, ?)
    ''', (issue_id, return_date, condition_at_return, processed_by, notes))
    db.execute(
        "UPDATE copies SET status = 'Available', condition = ? WHERE id = ?",
        (condition_at_return, copy_id)
    )
    db.execute(
        "UPDATE book_issues SET status = 'Returned' WHERE id = ?",
        (issue_id,)
    )
    db.execute('''
        UPDATE books SET available_copies = available_copies + 1
        WHERE id = (SELECT book_id FROM copies WHERE id = ?)
    ''', (copy_id,))
    db.commit()

def renew_issue(issue_id, new_due_date):
    """Extend an active loan: push out the due date, bump the renewal counter."""
    db = get_db()
    db.execute('''
        UPDATE book_issues
        SET due_date = ?,
            renewal_count = renewal_count + 1,
            last_renewed_date = ?
        WHERE id = ?
    ''', (new_due_date, date.today().isoformat(), issue_id))
    db.commit()


def get_book_id_for_copy(copy_id):
    db = get_db()
    row = db.execute('SELECT book_id FROM copies WHERE id = ?', (copy_id,)).fetchone()
    return row['book_id'] if row else None


def get_available_copies_count(book_id):
    db = get_db()
    result = db.execute(
        "SELECT COUNT(*) as count FROM copies WHERE book_id = ? AND status = 'Available'",
        (book_id,)
    ).fetchone()
    return result['count'] if result else 0


def get_member_issues(member_id):
    db = get_db()
    return db.execute('''
        SELECT bi.id, bi.issue_date, bi.due_date, bi.status,
               b.title, b.isbn
        FROM book_issues bi
        JOIN copies c ON bi.copy_id = c.id
        JOIN books b ON c.book_id = b.id
        WHERE bi.member_id = ?
        ORDER BY bi.issue_date DESC
    ''', (member_id,)).fetchall()


def record_fine(return_id, member_id, fine_type, amount, status='Unpaid',
                collected_by=None, waived=0, commit=True):
    """Insert a fine. `waived` is any amount already covered by waiver credit;
    when it covers the whole fine the status is forced to 'Waived'. Returns the
    new fine's id so callers can attach waiver-credit records to it."""
    db = get_db()
    if waived and waived >= amount - 1e-6:
        status = 'Waived'
    cur = db.execute('''
        INSERT INTO fines
        (return_id, member_id, fine_type, amount, waived, status, paid_date, collected_by)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ''', (return_id, member_id, fine_type, amount, waived, status,
          date.today().isoformat() if status == 'Paid' else None,
          collected_by))
    if commit:
        db.commit()
    return cur.lastrowid


def get_return_id_for_issue(issue_id):
    db = get_db()
    result = db.execute(
        'SELECT id FROM book_returns WHERE issue_id = ?',
        (issue_id,)
    ).fetchone()
    return result['id'] if result else None


def get_unpaid_fines():
    db = get_db()
    return db.execute('''
        SELECT f.id, f.amount, f.waived, ROUND(f.amount - f.waived, 2) AS payable,
               f.fine_type, f.status,
               m.first_name, m.last_name, m.member_code,
               b.title, br.return_date
        FROM fines f
        JOIN members m ON f.member_id = m.id
        JOIN book_returns br ON f.return_id = br.id
        JOIN book_issues bi ON br.issue_id = bi.id
        JOIN copies c ON bi.copy_id = c.id
        JOIN books b ON c.book_id = b.id
        WHERE f.status = 'Unpaid'
        ORDER BY br.return_date DESC
    ''').fetchall()

def mark_fine_paid(fine_id, collected_by):
    db = get_db()
    db.execute('''
        UPDATE fines 
        SET status = 'Paid', 
            paid_date = date('now'),
            collected_by = ?
        WHERE id = ?
    ''', (collected_by, fine_id))
    db.commit()

def get_unpaid_fines_for_member(member_id):
    db = get_db()
    return db.execute('''
        SELECT f.id, f.amount, f.waived, ROUND(f.amount - f.waived, 2) AS payable,
               f.fine_type, b.title
        FROM fines f
        JOIN book_returns br ON f.return_id = br.id
        JOIN book_issues bi ON br.issue_id = bi.id
        JOIN copies c ON bi.copy_id = c.id
        JOIN books b ON c.book_id = b.id
        WHERE f.member_id = ? AND f.status = 'Unpaid'
        ORDER BY br.return_date DESC
    ''', (member_id,)).fetchall()


def mark_all_unpaid_fines_paid(member_id, collected_by):
    db = get_db()
    db.execute('''
        UPDATE fines SET status='Paid', paid_date=date('now'), collected_by=?
        WHERE member_id=? AND status='Unpaid'
    ''', (collected_by, member_id))
    db.commit()


def get_member_fines(member_id):
    db = get_db()
    return db.execute('''
        SELECT f.id, f.amount, f.waived, ROUND(f.amount - f.waived, 2) AS payable,
               f.fine_type, f.status, f.paid_date,
               b.title, br.return_date
        FROM fines f
        JOIN book_returns br ON f.return_id = br.id
        JOIN book_issues bi ON br.issue_id = bi.id
        JOIN copies c ON bi.copy_id = c.id
        JOIN books b ON c.book_id = b.id
        WHERE f.member_id = ?
        ORDER BY br.return_date DESC
    ''', (member_id,)).fetchall()