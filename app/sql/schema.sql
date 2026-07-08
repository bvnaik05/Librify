-- THIS library's identity (single-row). Its presence marks the app as
-- "configured"; join_code is what members register with. Created by the
-- first-run setup wizard.
CREATE TABLE library (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    join_code TEXT NOT NULL UNIQUE,
    address TEXT,
    city TEXT,
    contact_email TEXT,
    contact_phone TEXT,
    payment_qr TEXT,               -- base64 data-URI of the library's UPI payment QR
    smtp_provider TEXT,            -- gmail / outlook / yahoo / zoho (SMTP host/port preset)
    smtp_email TEXT,               -- the library's own sending address
    smtp_password_enc TEXT,        -- app password, Fernet-encrypted (key from SECRET_KEY)
    reminders_enabled INTEGER DEFAULT 0,  -- 1 once a verified mailbox is connected
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Stores publisher information once, referenced by many books
CREATE TABLE publishers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    contact TEXT
);

-- Stores categories once, referenced by many books  
CREATE TABLE categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);

-- Represents a book TITLE, not a physical copy
CREATE TABLE books (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    isbn TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    author TEXT NOT NULL,
    publisher_id INTEGER REFERENCES publishers(id),
    category_id INTEGER REFERENCES categories(id),
    edition TEXT,
    cover_id INTEGER,              -- Open Library cover id (covers.openlibrary.org/b/id/{cover_id})
    total_copies INTEGER DEFAULT 0,
    available_copies INTEGER DEFAULT 0
);

-- Represents ONE physical copy of a book
CREATE TABLE copies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id INTEGER NOT NULL REFERENCES books(id),
    condition TEXT DEFAULT 'Good',  -- Good / Fair / Poor
    status TEXT DEFAULT 'Available', -- Available / Issued / Discarded
    location TEXT  -- shelf location
);

-- Library members who borrow books
CREATE TABLE members (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_code TEXT UNIQUE NOT NULL,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT UNIQUE,
    phone TEXT,
    membership_start DATE NOT NULL,
    membership_expiry DATE NOT NULL,
    status TEXT DEFAULT 'Active',  -- Active / Suspended / Expired
    auto_suspended INTEGER DEFAULT 0,  -- 1 = suspended by the escalation automation
    password_hash TEXT,            -- set for email/password signups (NULL for Google-only)
    google_sub TEXT,               -- Google account id ("sub" claim) for OAuth logins
    avatar_url TEXT,               -- profile picture from Google
    approval_status TEXT NOT NULL DEFAULT 'Approved', -- Pending / Approved / Rejected (self-signups start Pending)
    onboarded_prefs INTEGER DEFAULT 0, -- 1 once the member has picked favourite genres/authors
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP, -- defaulted so every member row is timestamped
    last_login DATETIME
);

-- Staff and admin accounts (NOT members)
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL,  -- 'admin' or 'staff'
    full_name TEXT NOT NULL,
    is_active INTEGER DEFAULT 1
);

-- Records every book issue event
CREATE TABLE book_issues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    copy_id INTEGER NOT NULL REFERENCES copies(id),
    member_id INTEGER NOT NULL REFERENCES members(id),
    issued_by INTEGER NOT NULL REFERENCES users(id),
    issue_date DATE NOT NULL,
    due_date DATE NOT NULL,
    status TEXT DEFAULT 'Active',  -- Active / Returned
    renewal_count INTEGER DEFAULT 0,     -- number of online renewals used
    last_renewed_date DATE               -- date of the most recent renewal
);

-- Records every return event
CREATE TABLE book_returns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    issue_id INTEGER NOT NULL REFERENCES book_issues(id),
    return_date DATE NOT NULL,
    condition_at_return TEXT NOT NULL,
    processed_by INTEGER NOT NULL REFERENCES users(id),
    notes TEXT
);

-- Records copies that entered via donation
CREATE TABLE book_donations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    copy_id INTEGER NOT NULL REFERENCES copies(id),
    donor_name TEXT NOT NULL,
    donor_phone TEXT,
    donation_date DATE NOT NULL,
    received_by INTEGER NOT NULL REFERENCES users(id),
    notes TEXT
);

-- Records copies that were purchased
CREATE TABLE book_purchases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    copy_id INTEGER NOT NULL REFERENCES copies(id),
    vendor_name TEXT NOT NULL,
    cost REAL NOT NULL,
    purchase_date DATE NOT NULL,
    purchased_by INTEGER NOT NULL REFERENCES users(id),
    invoice_number TEXT
);

-- Records copies that were discarded
CREATE TABLE book_discards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    copy_id INTEGER NOT NULL REFERENCES copies(id),
    reason TEXT NOT NULL,
    discard_date DATE NOT NULL,
    authorised_by INTEGER NOT NULL REFERENCES users(id),
    notes TEXT
);

-- Book reservations — a member's claim on a title that is unavailable now.
-- (Historically named "waitlist"; the table name is kept for data continuity.)
CREATE TABLE waitlist (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id INTEGER NOT NULL REFERENCES books(id),
    member_id INTEGER NOT NULL REFERENCES members(id),
    requested_date DATE NOT NULL,
    status TEXT DEFAULT 'Waiting',  -- Waiting / Notified / Fulfilled / Cancelled / Expired
    notified_date DATE,             -- when a copy was held for this member
    expiry_date DATE,               -- pickup deadline while Notified
    UNIQUE(book_id, member_id)  -- one entry per member per book
);

-- Fine records linked to returns
CREATE TABLE fines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    return_id INTEGER NOT NULL REFERENCES book_returns(id),
    member_id INTEGER NOT NULL REFERENCES members(id),
    fine_type TEXT NOT NULL,  -- 'Overdue' or 'Damage'
    amount REAL NOT NULL,
    waived REAL NOT NULL DEFAULT 0, -- rupees knocked off by Wordplay waiver credit
    status TEXT DEFAULT 'Unpaid',  -- Unpaid / Paid / Waived (fully covered by credit)
    paid_date DATE,
    collected_by INTEGER REFERENCES users(id)
);

-- Configurable library settings (key-value store)
CREATE TABLE library_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    description TEXT
);

-- Default settings
INSERT INTO library_settings (key, value, description) VALUES
    ('loan_period_days', '14', 'Number of days a member can borrow a book'),
    ('fine_per_day', '5', 'Fine amount in rupees per overdue day'),
    ('max_books_per_member', '3', 'Maximum books a member can have issued at once'),
    ('damage_fine_fair', '50', 'Fine in rupees when book is returned in Fair condition (was Good)'),
    ('damage_fine_poor', '150', 'Fine in rupees when book is returned in Poor condition'),
    ('max_renewals', '2', 'Maximum times a member can renew a book online before returning it'),
    ('overdue_suspend_days', '40', 'Days overdue after which a member is automatically suspended'),
    ('reservation_hold_days', '3', 'Days a returned copy is held for the next reserver before the reservation expires'),
    ('membership_fee', '500', 'Membership fee in rupees per period'),
    ('membership_period_days', '30', 'Length of one paid membership period in days');

-- ── Paid membership ────────────────────────────────────────────────────────
-- One row per membership payment attempt. A member pays the library's fee via
-- the uploaded QR and submits their UPI reference; an admin manually verifies
-- it before the membership activates. Also used for monthly renewals.
CREATE TABLE membership_payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES members(id),
    amount REAL NOT NULL,
    upi_ref TEXT NOT NULL,                       -- UPI ref (manual) or Razorpay order/payment id
    period_days INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'Submitted',    -- Created (razorpay, unpaid) / Submitted (manual) / Verified / Rejected
    provider TEXT NOT NULL DEFAULT 'manual',     -- manual | razorpay
    razorpay_order_id TEXT,
    razorpay_payment_id TEXT,
    submitted_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    verified_by INTEGER REFERENCES users(id),    -- NULL for razorpay (auto-verified)
    verified_at DATETIME,
    note TEXT
);

-- Favourite genres/authors a member picks during onboarding — seeds the
-- recommendation engine before they have any borrowing history.
CREATE TABLE member_preferences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES members(id),
    pref_type TEXT NOT NULL,                     -- 'category' | 'author'
    category_id INTEGER REFERENCES categories(id),
    author TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(member_id, pref_type, category_id, author)
);

-- ── Wordplay (member mini-games) ───────────────────────────────────────────
-- One row per member per game per day — the UNIQUE constraint enforces the
-- "one play (and one coin) per game per day" rule at the DB level.
CREATE TABLE game_plays (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES members(id),
    game TEXT NOT NULL,              -- 'oddbook' | 'strands'
    play_date DATE NOT NULL,
    score INTEGER NOT NULL DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(member_id, game, play_date)
);

-- Coin ledger: +ve rows are earned (one per game/day), -ve rows are voucher
-- redemptions. Balance is SUM(delta) — a single source of truth for spend.
CREATE TABLE game_coins (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES members(id),
    delta INTEGER NOT NULL,
    reason TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Fee-waiver vouchers bought with coins. Redeeming tops up a member's "waiver
-- wallet" (credit_remaining); that credit reduces real fines coupon-style, at
-- the desk or against standing unpaid rows. Active while credit remains.
CREATE TABLE game_vouchers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES members(id),
    tier TEXT NOT NULL,              -- Bronze | Silver | Gold
    coins_spent INTEGER NOT NULL,
    fine_credit REAL NOT NULL,       -- face value in rupees
    credit_remaining REAL,           -- unused rupees (the wallet balance)
    status TEXT DEFAULT 'Active',    -- Active (credit left) | Redeemed (spent)
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Strands (daily word-hunt) completions — one immutable row per member per day.
-- Backs the game's stats, reading streaks, daily rank and leaderboards. The
-- daily coin + weekly points still flow through game_plays like the other games.
CREATE TABLE strands_completions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES members(id),
    play_date DATE NOT NULL,
    completed INTEGER NOT NULL DEFAULT 0,   -- 1 = every theme word found
    words_found INTEGER NOT NULL DEFAULT 0,
    total_words INTEGER NOT NULL DEFAULT 0,
    hints_used INTEGER NOT NULL DEFAULT 0,
    time_seconds INTEGER,                   -- solve time; NULL if abandoned
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(member_id, play_date)
);

-- Audit trail of every rupee of waiver credit applied to a fine / at the desk.
CREATE TABLE fine_waivers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id INTEGER NOT NULL REFERENCES members(id),
    fine_id INTEGER REFERENCES fines(id),
    voucher_id INTEGER REFERENCES game_vouchers(id),
    amount REAL NOT NULL,
    note TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Audit trail for all significant actions
CREATE TABLE audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id),
    action TEXT NOT NULL,
    entity_type TEXT,
    entity_id INTEGER,
    details TEXT,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------------------------------------------------------
-- Indexes
-- Every recurring query filters/joins on a foreign key or a status column;
-- without these SQLite falls back to full table scans. Composite indexes are
-- ordered so the most selective equality column (the FK) comes first, with the
-- status column second so status-scoped lookups stay covered.
-- ---------------------------------------------------------------------------

-- copies: availability lookups per title (get_available_copies*)
CREATE INDEX IF NOT EXISTS idx_copies_book_status ON copies(book_id, status);

-- books: catalogue joins + ordered listing
CREATE INDEX IF NOT EXISTS idx_books_publisher ON books(publisher_id);
CREATE INDEX IF NOT EXISTS idx_books_category  ON books(category_id);
CREATE INDEX IF NOT EXISTS idx_books_title     ON books(title);

-- book_issues: the busiest table — per-member active counts, escalation scans,
-- copy/staff joins.
CREATE INDEX IF NOT EXISTS idx_issues_member_status ON book_issues(member_id, status);
CREATE INDEX IF NOT EXISTS idx_issues_status_due    ON book_issues(status, due_date);
CREATE INDEX IF NOT EXISTS idx_issues_copy          ON book_issues(copy_id);
CREATE INDEX IF NOT EXISTS idx_issues_issued_by     ON book_issues(issued_by);

-- book_returns: linked from every fine/history query
CREATE INDEX IF NOT EXISTS idx_returns_issue        ON book_returns(issue_id);
CREATE INDEX IF NOT EXISTS idx_returns_processed_by ON book_returns(processed_by);

-- fines: unpaid lookups per member + return joins
CREATE INDEX IF NOT EXISTS idx_fines_member_status ON fines(member_id, status);
CREATE INDEX IF NOT EXISTS idx_fines_return        ON fines(return_id);
CREATE INDEX IF NOT EXISTS idx_fines_collected_by  ON fines(collected_by);

-- members: portal login lookups (email/password and Google), the pending
-- approval queue, and status-scoped scans (expiry sync, auto-suspend).
CREATE UNIQUE INDEX IF NOT EXISTS idx_members_google_sub ON members(google_sub) WHERE google_sub IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_members_email    ON members(email);
CREATE INDEX IF NOT EXISTS idx_members_approval ON members(approval_status);
CREATE INDEX IF NOT EXISTS idx_members_status   ON members(status);

-- waitlist: queue ordering + active-demand counts per title
CREATE INDEX IF NOT EXISTS idx_waitlist_book_status ON waitlist(book_id, status);
CREATE INDEX IF NOT EXISTS idx_waitlist_member      ON waitlist(member_id);

-- acquisition/discard ledgers: joined by copy
CREATE INDEX IF NOT EXISTS idx_donations_copy ON book_donations(copy_id);
CREATE INDEX IF NOT EXISTS idx_purchases_copy ON book_purchases(copy_id);
CREATE INDEX IF NOT EXISTS idx_discards_copy  ON book_discards(copy_id);

-- audit_log: newest-first listing and per-entity/user history
CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_log(timestamp);
CREATE INDEX IF NOT EXISTS idx_audit_user      ON audit_log(user_id);
CREATE INDEX IF NOT EXISTS idx_audit_entity    ON audit_log(entity_type, entity_id);

-- wordplay: per-member play history + weekly leaderboard scans
CREATE INDEX IF NOT EXISTS idx_game_plays_member   ON game_plays(member_id);
CREATE INDEX IF NOT EXISTS idx_game_plays_date     ON game_plays(play_date);
CREATE INDEX IF NOT EXISTS idx_game_coins_member   ON game_coins(member_id);
CREATE INDEX IF NOT EXISTS idx_game_vouchers_member ON game_vouchers(member_id);
CREATE INDEX IF NOT EXISTS idx_fine_waivers_member  ON fine_waivers(member_id);
CREATE INDEX IF NOT EXISTS idx_fine_waivers_fine    ON fine_waivers(fine_id);

-- paid membership + preferences
CREATE INDEX IF NOT EXISTS idx_mpay_member_status ON membership_payments(member_id, status);
CREATE INDEX IF NOT EXISTS idx_mpay_status        ON membership_payments(status);
CREATE INDEX IF NOT EXISTS idx_mpay_rzp_order     ON membership_payments(razorpay_order_id);
CREATE INDEX IF NOT EXISTS idx_member_prefs_member ON member_preferences(member_id);

-- strands: per-member history + the fastest-today / streak leaderboards
CREATE INDEX IF NOT EXISTS idx_strands_member ON strands_completions(member_id);
CREATE INDEX IF NOT EXISTS idx_strands_date   ON strands_completions(play_date);
CREATE INDEX IF NOT EXISTS idx_strands_leaderboard ON strands_completions(play_date, completed, time_seconds);