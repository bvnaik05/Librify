"""Add the strands_completions table that backs the Strands game's stats,
streaks, daily rank and dedicated leaderboards.

Additive and idempotent — safe to run more than once. Run from the project root:
    python migrate_add_strands_stats.py
"""
import os
import sqlite3
from datetime import datetime

DB_PATH = os.environ.get('DATABASE_PATH', 'librify.db')

DDL = [
    '''CREATE TABLE IF NOT EXISTS strands_completions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        member_id INTEGER NOT NULL REFERENCES members(id),
        play_date DATE NOT NULL,
        completed INTEGER NOT NULL DEFAULT 0,   -- 1 = every theme word found
        words_found INTEGER NOT NULL DEFAULT 0,
        total_words INTEGER NOT NULL DEFAULT 0,
        hints_used INTEGER NOT NULL DEFAULT 0,
        time_seconds INTEGER,                   -- solve time; NULL if abandoned
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(member_id, play_date)            -- one immutable play per day
    )''',
    'CREATE INDEX IF NOT EXISTS idx_strands_member ON strands_completions(member_id)',
    'CREATE INDEX IF NOT EXISTS idx_strands_date   ON strands_completions(play_date)',
    'CREATE INDEX IF NOT EXISTS idx_strands_leaderboard ON strands_completions(play_date, completed, time_seconds)',
]


def main():
    if not os.path.exists(DB_PATH):
        raise SystemExit(f'Database not found: {DB_PATH}')

    backup = f'{DB_PATH}.pre-strands-{datetime.now():%Y%m%d-%H%M%S}.bak'
    with open(DB_PATH, 'rb') as src, open(backup, 'wb') as dst:
        dst.write(src.read())
    print(f'Backup written: {backup}')

    con = sqlite3.connect(DB_PATH)
    for stmt in DDL:
        con.execute(stmt)
    con.commit()

    cols = [r[1] for r in con.execute('PRAGMA table_info(strands_completions)').fetchall()]
    con.close()
    print('strands_completions columns:', cols)
    print('Done.')


if __name__ == '__main__':
    main()
