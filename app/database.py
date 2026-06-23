import sqlite3
from flask import current_app, g

def get_db():
    # g is Flask's per-request global storage
    # If no connection exists for this request, create one
    if 'db' not in g:
        g.db = sqlite3.connect(
            current_app.config['DATABASE'],
            detect_types=sqlite3.PARSE_DECLTYPES
        )
        # Return rows as dictionaries instead of tuples
        g.db.row_factory = sqlite3.Row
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