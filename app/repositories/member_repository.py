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