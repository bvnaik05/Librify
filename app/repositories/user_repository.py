from app.database import get_db


def get_all_users():
    db = get_db()
    return db.execute(
        'SELECT id, username, role, full_name, is_active FROM users ORDER BY full_name'
    ).fetchall()


def get_user_by_id(user_id):
    db = get_db()
    return db.execute(
        'SELECT id, username, role, full_name, is_active FROM users WHERE id = ?',
        (user_id,)
    ).fetchone()


def get_user_by_username(username):
    db = get_db()
    return db.execute(
        'SELECT * FROM users WHERE username = ?', (username,)
    ).fetchone()


def create_user(username, password_hash, role, full_name):
    db = get_db()
    db.execute(
        'INSERT INTO users (username, password_hash, role, full_name) VALUES (?, ?, ?, ?)',
        (username, password_hash, role, full_name)
    )
    db.commit()


def update_user(user_id, full_name, role):
    db = get_db()
    db.execute(
        'UPDATE users SET full_name = ?, role = ? WHERE id = ?',
        (full_name, role, user_id)
    )
    db.commit()


def set_active(user_id, is_active):
    db = get_db()
    db.execute('UPDATE users SET is_active = ? WHERE id = ?', (is_active, user_id))
    db.commit()


def update_password(user_id, password_hash):
    db = get_db()
    db.execute('UPDATE users SET password_hash = ? WHERE id = ?', (password_hash, user_id))
    db.commit()


def get_setting(key, default=None):
    db = get_db()
    row = db.execute('SELECT value FROM library_settings WHERE key = ?', (key,)).fetchone()
    return row['value'] if row else default


def get_all_settings():
    db = get_db()
    return db.execute('SELECT key, value, description FROM library_settings ORDER BY key').fetchall()


def upsert_setting(key, value):
    db = get_db()
    db.execute(
        'INSERT INTO library_settings (key, value) VALUES (?, ?) '
        'ON CONFLICT(key) DO UPDATE SET value = excluded.value',
        (key, value)
    )
    db.commit()


def log_action(user_id, action, entity_type=None, entity_id=None, details=None):
    db = get_db()
    db.execute(
        'INSERT INTO audit_log (user_id, action, entity_type, entity_id, details) '
        'VALUES (?, ?, ?, ?, ?)',
        (user_id, action, entity_type, entity_id, details)
    )
    db.commit()
