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
    total_copies INTEGER DEFAULT 0,
    available_copies INTEGER DEFAULT 0,
    gutenberg_id      INTEGER DEFAULT NULL,
    gutenberg_checked INTEGER DEFAULT 0   -- 0=unchecked, 1=checked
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
    created_at DATETIME,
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
    status TEXT DEFAULT 'Unpaid',  -- Unpaid / Paid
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
    ('reservation_hold_days', '3', 'Days a returned copy is held for the next reserver before the reservation expires');

-- Cache of fetched + cleaned Gutenberg book HTML (avoids re-fetching on every open)
-- gutenberg_id is nullable: some books are resolved via title/author search
-- without a known Gutenberg id.
CREATE TABLE IF NOT EXISTS book_content_cache (
    book_id      INTEGER PRIMARY KEY REFERENCES books(id),
    gutenberg_id INTEGER,
    html         TEXT NOT NULL,
    chapters     TEXT NOT NULL,
    cached_at    DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Cache of fetched book descriptions + author bios (Wikipedia / Google Books)
CREATE TABLE IF NOT EXISTS book_meta_cache (
    book_id     INTEGER PRIMARY KEY REFERENCES books(id),
    description TEXT,
    author_bio  TEXT,
    cached_at   DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Member digital (e-book) rentals from the portal
CREATE TABLE IF NOT EXISTS digital_rentals (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    member_id    INTEGER NOT NULL REFERENCES members(id),
    book_id      INTEGER NOT NULL REFERENCES books(id),
    gutenberg_id INTEGER,
    rental_start DATE NOT NULL,
    rental_end   DATE NOT NULL,
    amount       REAL NOT NULL DEFAULT 15.0,
    status       TEXT NOT NULL DEFAULT 'Active'  -- Active / Expired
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

-- members: portal login lookups (email/password and Google)
CREATE UNIQUE INDEX IF NOT EXISTS idx_members_google_sub ON members(google_sub) WHERE google_sub IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_members_email ON members(email);

-- waitlist: queue ordering + active-demand counts per title
CREATE INDEX IF NOT EXISTS idx_waitlist_book_status ON waitlist(book_id, status);
CREATE INDEX IF NOT EXISTS idx_waitlist_member      ON waitlist(member_id);

-- acquisition/discard ledgers: joined by copy
CREATE INDEX IF NOT EXISTS idx_donations_copy ON book_donations(copy_id);
CREATE INDEX IF NOT EXISTS idx_purchases_copy ON book_purchases(copy_id);
CREATE INDEX IF NOT EXISTS idx_discards_copy  ON book_discards(copy_id);

-- digital_rentals: portal history + expiry sweeps
CREATE INDEX IF NOT EXISTS idx_rentals_member ON digital_rentals(member_id);
CREATE INDEX IF NOT EXISTS idx_rentals_status ON digital_rentals(status);

-- audit_log: newest-first listing and per-entity/user history
CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_log(timestamp);
CREATE INDEX IF NOT EXISTS idx_audit_user      ON audit_log(user_id);
CREATE INDEX IF NOT EXISTS idx_audit_entity    ON audit_log(entity_type, entity_id);