import sqlite3
from flask import current_app, g

def get_db():
    # g is Flask's per-request global storage
    # If no connection exists for this request, create one
    if 'db' not in g:
        g.db = sqlite3.connect(
            current_app.config['DATABASE'],
            timeout=30,           # wait up to 30s for a lock instead of failing
        )
        # Return rows as dictionaries instead of tuples
        g.db.row_factory = sqlite3.Row
        # WAL lets readers and a writer work concurrently (needed now the dev
        # server is threaded); busy_timeout makes any writer wait for the lock
        # rather than raising "database is locked".
        g.db.execute('PRAGMA journal_mode = WAL')
        g.db.execute('PRAGMA busy_timeout = 30000')
        # SQLite disables foreign-key enforcement per-connection by default, so
        # the REFERENCES declared in the schema are inert without this. Enabling
        # it keeps orphan rows (e.g. an issue pointing at a deleted copy) out.
        g.db.execute('PRAGMA foreign_keys = ON')
    return g.db

def close_db(e=None):
    # Remove connection from g and close it
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db(app):
    # Register close_db to run automatically after each request
    app.teardown_appcontext(close_db)

def create_tables(app):
    with app.app_context():
        db = get_db()
        with open('app/sql/schema.sql', 'r') as f:
            db.executescript(f.read())
        db.commit()
        print("Tables created successfully")