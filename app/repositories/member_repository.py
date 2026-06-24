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
               f.amount as fine_amount, f.status as fine_status
        FROM book_issues bi
        JOIN copies c ON bi.copy_id = c.id
        JOIN books b ON c.book_id = b.id
        LEFT JOIN book_returns br ON br.issue_id = bi.id
        LEFT JOIN fines f ON f.return_id = br.id
        WHERE bi.member_id = ?
        ORDER BY bi.issue_date DESC
    ''', (member_id,)).fetchall()