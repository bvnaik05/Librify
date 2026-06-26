-- Migration v2: Add library_settings and audit_log tables
-- Run once against an existing librify.db

CREATE TABLE IF NOT EXISTS library_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    description TEXT
);

INSERT OR IGNORE INTO library_settings (key, value, description) VALUES
    ('loan_period_days', '14', 'Number of days a member can borrow a book'),
    ('fine_per_day', '5', 'Fine amount in rupees per overdue day'),
    ('max_books_per_member', '3', 'Maximum books a member can have issued at once'),
    ('damage_fine_fair', '50', 'Fine in rupees when book is returned in Fair condition (was Good)'),
    ('damage_fine_poor', '150', 'Fine in rupees when book is returned in Poor condition');

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id),
    action TEXT NOT NULL,
    entity_type TEXT,
    entity_id INTEGER,
    details TEXT,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
);
