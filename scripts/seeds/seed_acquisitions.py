"""
Seeds acquisitions: 30 donations, 25 purchases, 15 discards.
Each links to a real copy that isn't already in an acquisition record.
Uses varied past dates over the last 2 years.
"""
import sqlite3, random
from datetime import date, timedelta

DB = 'librify.db'

DONORS = [
    ("Arjun Mehta",       "9876501234"),
    ("Sunita Krishnan",   "9845609871"),
    ("Ravi Shankar",      "9823456000"),
    ("Meera Pillai",      "9812300011"),
    ("Anand Verma",       "9801111222"),
    ("Preethi Nair",      "9790222333"),
    ("Vijay Iyer",        "9779333444"),
    ("Lakshmi Rao",       "9768444555"),
    ("Deepak Sharma",     "9757555666"),
    ("Kavitha Reddy",     "9746666777"),
    ("Suresh Bhat",       "9735777888"),
    ("Nalini Desai",      "9724888999"),
    ("Rajesh Gupta",      "9713999000"),
    ("Padma Choudhary",   "9702000111"),
    ("Harish Kapoor",     "9691111222"),
]

VENDORS = [
    ("Oxford Book Store",    "INV-OX-{:04d}",  300,  900),
    ("Strand Book Stall",    "INV-SB-{:04d}",  250,  800),
    ("Flipkart Books",       "INV-FK-{:04d}",  199,  650),
    ("Amazon India",         "INV-AZ-{:04d}",  220,  750),
    ("Higginbothams",        "INV-HB-{:04d}",  280,  850),
    ("Crossword Bookstores", "INV-CW-{:04d}",  350,  1100),
    ("Sapna Book House",     "INV-SP-{:04d}",  180,  600),
]

DISCARD_REASONS = [
    "Pages torn beyond repair",
    "Water damaged — mould detected",
    "Spine broken, pages falling out",
    "Heavily annotated throughout",
    "Cover missing, pages yellowed",
    "Lost — overdue member paid replacement cost",
    "Outdated edition, superseded",
    "Duplicate copy — excess inventory",
    "Irreparable binding damage",
    "Fire/smoke damage",
]

DONATION_NOTES = [
    "Donated in good condition",
    "Minor wear on cover",
    "Ex-library copy from school",
    "Gift from retiring professor",
    "Estate donation",
    "Corporate CSR contribution",
    "",
    "Donated anonymously through drop-box",
    "Part of a bulk donation",
    "Donated by local reading club",
]


def random_date(days_back_max, days_back_min=1):
    offset = random.randint(days_back_min, days_back_max)
    return (date.today() - timedelta(days=offset)).isoformat()


def get_free_copies(conn, n):
    """Return n copy IDs not already in any acquisition table."""
    rows = conn.execute('''
        SELECT c.id, c.condition FROM copies c
        WHERE c.id NOT IN (SELECT copy_id FROM book_donations)
          AND c.id NOT IN (SELECT copy_id FROM book_purchases)
          AND c.id NOT IN (SELECT copy_id FROM book_discards)
          AND c.status = "Available"
        ORDER BY RANDOM()
        LIMIT ?
    ''', (n,)).fetchall()
    return rows


def run():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    admin = conn.execute("SELECT id FROM users WHERE username='admin'").fetchone()['id']

    total_needed = 30 + 25 + 15
    pool = get_free_copies(conn, total_needed)
    if len(pool) < total_needed:
        print(f"Only {len(pool)} free copies available (need {total_needed}). Seeding what we can.")

    pool = list(pool)
    random.shuffle(pool)

    donation_copies = pool[:30]
    purchase_copies = pool[30:55]
    discard_copies  = pool[55:70]

    # ── Donations ─────────────────────────────────────────────────
    print(f"\n-- Donations ({len(donation_copies)}) --------------------------------")
    for i, copy in enumerate(donation_copies):
        donor = random.choice(DONORS)
        note  = random.choice(DONATION_NOTES)
        dt    = random_date(730, 7)
        conn.execute('''
            INSERT INTO book_donations
                (copy_id, donor_name, donor_phone, donation_date, received_by, notes)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (copy['id'], donor[0], donor[1], dt, admin, note))
        print(f"  [{i+1:2d}] copy#{copy['id']:4d} [{copy['condition']:<4}]  {donor[0]:<22}  {dt}")

    conn.commit()

    # ── Purchases ─────────────────────────────────────────────────
    print(f"\n-- Purchases ({len(purchase_copies)}) --------------------------------")
    inv_counter = random.randint(1000, 2000)
    for i, copy in enumerate(purchase_copies):
        vendor, inv_fmt, cost_lo, cost_hi = random.choice(VENDORS)
        cost    = round(random.uniform(cost_lo, cost_hi), 2)
        invoice = inv_fmt.format(inv_counter)
        inv_counter += random.randint(1, 15)
        dt = random_date(730, 7)
        conn.execute('''
            INSERT INTO book_purchases
                (copy_id, vendor_name, cost, purchase_date, purchased_by, invoice_number)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (copy['id'], vendor, cost, dt, admin, invoice))
        print(f"  [{i+1:2d}] copy#{copy['id']:4d} [{copy['condition']:<4}]  {vendor:<24}  Rs {cost:7.2f}  {invoice}  {dt}")

    conn.commit()

    # ── Discards ──────────────────────────────────────────────────
    print(f"\n-- Discards ({len(discard_copies)}) ---------------------------------")
    for i, copy in enumerate(discard_copies):
        reason = random.choice(DISCARD_REASONS)
        dt = random_date(365, 7)
        conn.execute('''
            INSERT INTO book_discards
                (copy_id, reason, discard_date, authorised_by, notes)
            VALUES (?, ?, ?, ?, ?)
        ''', (copy['id'], reason, dt, admin, ''))
        # Mark copy as Discarded, update book counter
        conn.execute("UPDATE copies SET status='Discarded' WHERE id=?", (copy['id'],))
        conn.execute('''
            UPDATE books SET
                total_copies     = total_copies - 1,
                available_copies = available_copies - 1
            WHERE id = (SELECT book_id FROM copies WHERE id=?)
        ''', (copy['id'],))
        print(f"  [{i+1:2d}] copy#{copy['id']:4d} [{copy['condition']:<4}]  {reason[:50]}  {dt}")

    conn.commit()
    conn.close()

    # Summary
    conn2 = sqlite3.connect(DB)
    conn2.row_factory = sqlite3.Row
    d = conn2.execute('SELECT COUNT(*) as c FROM book_donations').fetchone()['c']
    p = conn2.execute('SELECT COUNT(*) as c FROM book_purchases').fetchone()['c']
    x = conn2.execute('SELECT COUNT(*) as c FROM book_discards').fetchone()['c']
    spent = conn2.execute('SELECT SUM(cost) as t FROM book_purchases').fetchone()['t']
    conn2.close()
    print(f"\nDone. Donations: {d}  |  Purchases: {p} (Rs {spent:.0f} total)  |  Discards: {x}")


if __name__ == '__main__':
    run()
