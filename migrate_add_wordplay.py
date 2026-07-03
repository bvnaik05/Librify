"""
Migration: add the Wordplay mini-game tables (member-side daily games).

Adds game_plays (one row per member/game/day, enforcing one play & one coin
per game per day), game_coins (coin ledger — earns and voucher spends), and
game_vouchers (fee-waiver vouchers bought with coins). Additive and safe to
re-run.

Run once: python migrate_add_wordplay.py
"""
import sqlite3, os

DB_PATH = os.path.join(os.path.dirname(__file__), 'librify.db')

STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS game_plays (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        member_id INTEGER NOT NULL REFERENCES members(id),
        game TEXT NOT NULL,
        play_date DATE NOT NULL,
        score INTEGER NOT NULL DEFAULT 0,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(member_id, game, play_date)
    )""",
    """CREATE TABLE IF NOT EXISTS game_coins (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        member_id INTEGER NOT NULL REFERENCES members(id),
        delta INTEGER NOT NULL,
        reason TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS game_vouchers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        member_id INTEGER NOT NULL REFERENCES members(id),
        tier TEXT NOT NULL,
        coins_spent INTEGER NOT NULL,
        fine_credit REAL NOT NULL,
        status TEXT DEFAULT 'Active',
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_game_plays_member    ON game_plays(member_id)",
    "CREATE INDEX IF NOT EXISTS idx_game_plays_date      ON game_plays(play_date)",
    "CREATE INDEX IF NOT EXISTS idx_game_coins_member    ON game_coins(member_id)",
    "CREATE INDEX IF NOT EXISTS idx_game_vouchers_member ON game_vouchers(member_id)",
]

conn = sqlite3.connect(DB_PATH)
for stmt in STATEMENTS:
    conn.execute(stmt)
conn.commit()
conn.close()
print(f"Wordplay migration complete: {len(STATEMENTS)} statements applied.")
