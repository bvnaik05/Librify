"""
Library onboarding — first-run setup for a single library per install.

The landing page targets librarians: the first thing a new library does is run
the setup wizard, which creates the library's identity, the first admin
account, and a join_code. Members then register with that code and wait for
admin approval. Once the `library` row exists the app is "configured" and the
wizard steps aside.
"""
import re
import secrets

from werkzeug.security import generate_password_hash

from app.database import get_db
from app.repositories import user_repository

# Unambiguous alphabet (no 0/O, 1/I) so a code is easy to read out and type.
_CODE_ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'
_EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


class SetupError(ValueError):
    """Validation/state failure during setup, carrying an HTTP status."""
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def get_library():
    db = get_db()
    return db.execute('SELECT * FROM library ORDER BY id LIMIT 1').fetchone()


def is_configured():
    """True once the library has been set up (a library row exists)."""
    return get_library() is not None


def _new_join_code(db):
    for _ in range(30):
        code = ''.join(secrets.choice(_CODE_ALPHABET) for _ in range(6))
        if not db.execute('SELECT 1 FROM library WHERE join_code = ?', (code,)).fetchone():
            return code
    raise SetupError('Could not allocate a join code, please retry', 500)


def setup(details):
    """Create the library and its first admin account. Returns the admin user
    row (dict) plus the freshly-minted join code. Refuses to run twice."""
    if is_configured():
        raise SetupError('This library is already set up', 409)

    lib_name = (details.get('library_name') or '').strip()
    admin_name = (details.get('admin_name') or '').strip()
    username = (details.get('username') or '').strip()
    password = details.get('password') or ''
    contact_email = (details.get('contact_email') or '').strip().lower()

    if not lib_name:
        raise SetupError('Please give your library a name')
    if not admin_name:
        raise SetupError('Please enter the administrator name')
    if not username:
        raise SetupError('Please choose an admin username')
    if len(password) < 8:
        raise SetupError('Admin password must be at least 8 characters')
    if contact_email and not _EMAIL_RE.match(contact_email):
        raise SetupError('Please enter a valid contact email')
    if user_repository.get_user_by_username(username):
        raise SetupError('That username is taken, choose another', 409)

    db = get_db()
    join_code = _new_join_code(db)
    cur = db.execute(
        '''INSERT INTO library (name, join_code, address, city, contact_email, contact_phone)
           VALUES (?, ?, ?, ?, ?, ?)''',
        (lib_name, join_code,
         (details.get('address') or '').strip() or None,
         (details.get('city') or '').strip() or None,
         contact_email or None,
         (details.get('contact_phone') or '').strip() or None)
    )
    library_id = cur.lastrowid

    admin_cur = db.execute(
        'INSERT INTO users (username, password_hash, role, full_name) VALUES (?, ?, ?, ?)',
        (username, generate_password_hash(password), 'admin', admin_name)
    )
    admin_id = admin_cur.lastrowid
    user_repository.log_action(admin_id, 'LIBRARY_SETUP', 'library', library_id,
                               f'{lib_name} configured; join code {join_code}')
    db.commit()

    admin = db.execute('SELECT id, username, role, full_name FROM users WHERE id = ?',
                       (admin_id,)).fetchone()
    return {'admin': dict(admin), 'join_code': join_code, 'library_name': lib_name}


def validate_join_code(code):
    """True if `code` matches this library's join code (case-insensitive)."""
    lib = get_library()
    if not lib:
        return False
    return (code or '').strip().upper() == lib['join_code'].upper()
