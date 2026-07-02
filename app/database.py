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
        # busy_timeout makes any writer wait for the lock rather than raising
        # "database is locked". (journal_mode=WAL is persistent in the DB file
        # and is set once at startup in init_db, not per connection.)
        g.db.execute('PRAGMA busy_timeout = 30000')
        # SQLite disables foreign-key enforcement per-connection by default, so
        # the REFERENCES declared in the schema are inert without this. Enabling
        # it keeps orphan rows (e.g. an issue pointing at a deleted copy) out.
        g.db.execute('PRAGMA foreign_keys = ON')
        # Latency tuning, all per-connection:
        #   synchronous=NORMAL  with WAL, skips the fsync on every commit while
        #                       staying crash-safe — the biggest write-latency win.
        #   cache_size=-8000    8 MB page cache so hot pages stay in memory.
        #   temp_store=MEMORY   sort/temp b-trees in RAM instead of temp files.
        #   mmap_size=128MB     read pages via the OS page cache, not read().
        g.db.execute('PRAGMA synchronous = NORMAL')
        g.db.execute('PRAGMA cache_size = -8000')
        g.db.execute('PRAGMA temp_store = MEMORY')
        g.db.execute('PRAGMA mmap_size = 134217728')
    return g.db

def close_db(e=None):
    # Remove connection from g and close it
    db = g.pop('db', None)
    if db is not None:
        db.close()

def init_db(app):
    # Register close_db to run automatically after each request
    app.teardown_appcontext(close_db)
    # WAL lets readers and a writer work concurrently (needed since the dev
    # server is threaded). The mode persists in the DB file, so set it once
    # here instead of paying the pragma on every request connection.
    conn = sqlite3.connect(app.config['DATABASE'], timeout=30)
    try:
        conn.execute('PRAGMA journal_mode = WAL')
    finally:
        conn.close()

def create_tables(app):
    with app.app_context():
        db = get_db()
        with open('app/sql/schema.sql', 'r') as f:
            db.executescript(f.read())
        db.commit()
        print("Tables created successfully")