from app.database import get_db

def get_user_by_username(username):
    db = get_db()
    return db.execute(
        'SELECT * FROM users WHERE username = ? AND is_active = 1',
        (username,)
    ).fetchone()