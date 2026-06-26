"""
Adds Indian-authored and popular books (with copies) + Indian members of mixed status.
Safe to re-run — skips duplicates by ISBN / email.
"""
import sqlite3, random, uuid
from datetime import date, timedelta

DB = 'librify.db'

# ── Books ────────────────────────────────────────────────────────────────────

BOOKS = [
    # Indian literature / authors
    ("978-0-14-303943-3", "The God of Small Things",             "Arundhati Roy"),
    ("978-0-14-028708-7", "A Fine Balance",                      "Rohinton Mistry"),
    ("978-0-14-303960-0", "The White Tiger",                     "Aravind Adiga"),
    ("978-0-14-310598-3", "Midnight's Children",                 "Salman Rushdie"),
    ("978-0-14-028709-4", "The Inheritance of Loss",             "Kiran Desai"),
    ("978-0-14-303944-0", "An Equal Music",                      "Vikram Seth"),
    ("978-0-14-303945-7", "A Suitable Boy",                      "Vikram Seth"),
    ("978-0-14-303946-4", "The Space Between Us",                "Thrity Umrigar"),
    ("978-0-14-303947-1", "Train to Pakistan",                   "Khushwant Singh"),
    ("978-0-14-303948-8", "Untouchable",                         "Mulk Raj Anand"),
    ("978-0-14-303949-5", "Coolie",                              "Mulk Raj Anand"),
    ("978-0-14-303950-1", "The Guide",                           "R. K. Narayan"),
    ("978-0-14-303951-8", "Swami and Friends",                   "R. K. Narayan"),
    ("978-0-14-303952-5", "Malgudi Days",                        "R. K. Narayan"),
    ("978-0-14-303953-2", "The Bachelor of Arts",                "R. K. Narayan"),
    ("978-0-14-303954-9", "Gitanjali",                           "Rabindranath Tagore"),
    ("978-0-14-303955-6", "The Home and the World",              "Rabindranath Tagore"),
    ("978-0-14-303956-3", "Gora",                                "Rabindranath Tagore"),
    ("978-0-14-303957-0", "Two Lives",                           "Vikram Seth"),
    ("978-0-14-303958-7", "The Namesake",                        "Jhumpa Lahiri"),
    ("978-0-14-303959-4", "Interpreter of Maladies",             "Jhumpa Lahiri"),
    ("978-0-14-303961-7", "Q & A",                               "Vikas Swarup"),
    ("978-0-14-303962-4", "Five Point Someone",                  "Chetan Bhagat"),
    ("978-0-14-303963-1", "The 3 Mistakes of My Life",           "Chetan Bhagat"),
    ("978-0-14-303964-8", "2 States",                            "Chetan Bhagat"),
    # Classic / popular (issuable)
    ("978-0-06-093546-9", "To Kill a Mockingbird",               "Harper Lee"),
    ("978-0-7432-7357-1", "1984",                                "George Orwell"),
    ("978-0-06-112008-4", "The Catcher in the Rye",              "J. D. Salinger"),
    ("978-0-7432-7356-4", "Animal Farm",                         "George Orwell"),
    ("978-0-14-028329-4", "Brave New World",                     "Aldous Huxley"),
    ("978-0-14-028330-0", "Of Mice and Men",                     "John Steinbeck"),
    ("978-0-14-028331-7", "The Grapes of Wrath",                 "John Steinbeck"),
    ("978-0-14-028332-4", "Lord of the Flies",                   "William Golding"),
    ("978-0-14-028333-1", "The Old Man and the Sea",             "Ernest Hemingway"),
    ("978-0-14-028334-8", "A Farewell to Arms",                  "Ernest Hemingway"),
]

# ── Members ──────────────────────────────────────────────────────────────────

MEMBERS = [
    # Active
    ("Aarav",    "Sharma",    "aarav.sharma@gmail.com",     "9876543210", "Active",    365),
    ("Priya",    "Patel",     "priya.patel@gmail.com",      "9845612370", "Active",    300),
    ("Rohan",    "Mehta",     "rohan.mehta@outlook.com",    "9823456781", "Active",    200),
    ("Ananya",   "Iyer",      "ananya.iyer@yahoo.com",      "9812345672", "Active",    180),
    ("Vikram",   "Nair",      "vikram.nair@gmail.com",      "9801234563", "Active",    365),
    ("Sneha",    "Joshi",     "sneha.joshi@gmail.com",      "9790123454", "Active",    90),
    ("Arjun",    "Reddy",     "arjun.reddy@gmail.com",      "9779012345", "Active",    270),
    ("Kavya",    "Singh",     "kavya.singh@gmail.com",      "9768901236", "Active",    365),
    ("Karthik",  "Pillai",    "karthik.pillai@gmail.com",   "9757890127", "Active",    140),
    ("Divya",    "Krishnan",  "divya.krishnan@gmail.com",   "9746789018", "Active",    365),
    # Suspended
    ("Rahul",    "Gupta",     "rahul.gupta@gmail.com",      "9735678909", "Suspended", 200),
    ("Pooja",    "Verma",     "pooja.verma@gmail.com",      "9724567890", "Suspended", 100),
    ("Suresh",   "Rao",       "suresh.rao@gmail.com",       "9713456781", "Suspended", 310),
    # Expired
    ("Meena",    "Desai",     "meena.desai@gmail.com",      "9702345672", "Expired",  -30),
    ("Aditya",   "Kapoor",    "aditya.kapoor@gmail.com",    "9691234563", "Expired",  -90),
    ("Lakshmi",  "Bhat",      "lakshmi.bhat@gmail.com",     "9680123454", "Expired",  -10),
    ("Nikhil",   "Choudhary", "nikhil.choudhary@gmail.com", "9669012345", "Expired", -120),
    ("Rashmi",   "Nair",      "rashmi.nair@gmail.com",      "9658901236", "Expired",  -60),
]


def run():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')

    # Ensure category
    def get_or_create_cat(name):
        row = conn.execute("SELECT id FROM categories WHERE name=?", (name,)).fetchone()
        if row:
            return row['id']
        cur = conn.execute("INSERT INTO categories (name) VALUES (?)", (name,))
        conn.commit()
        return cur.lastrowid

    indian_cat = get_or_create_cat('Indian Literature')
    fiction_cat = get_or_create_cat('Modern Fiction')

    INDIAN_ISBNS = {b[0] for b in BOOKS[:25]}
    SHELVES = ['F', 'G', 'H', 'I', 'J']

    books_added = 0
    copies_added = 0

    print("-- Books --------------------------------------------------")
    for isbn, title, author in BOOKS:
        if conn.execute('SELECT id FROM books WHERE isbn=?', (isbn,)).fetchone():
            continue
        cat = indian_cat if isbn in INDIAN_ISBNS else fiction_cat
        cur = conn.execute(
            'INSERT INTO books (isbn,title,author,category_id,edition,total_copies,available_copies)'
            ' VALUES (?,?,?,?,?,0,0)',
            (isbn, title, author, cat, '')
        )
        book_id = cur.lastrowid

        n = random.randint(2, 6)
        shelf = random.choice(SHELVES) + '-' + str(random.randint(1, 15))
        for _ in range(n):
            cond = random.choices(['Good','Fair','Poor'], weights=[75,20,5])[0]
            conn.execute(
                "INSERT INTO copies (book_id,condition,status,location) VALUES (?,?,'Available',?)",
                (book_id, cond, 'Shelf ' + shelf)
            )
        conn.execute('UPDATE books SET total_copies=?,available_copies=? WHERE id=?',
                     (n, n, book_id))
        books_added += 1
        copies_added += n
        print(f"  {title:<45} {n} cop{'y' if n==1 else 'ies'}")

    print(f"\n-- Members ------------------------------------------------")
    for first, last, email, phone, status, days_to_expiry in MEMBERS:
        if conn.execute('SELECT id FROM members WHERE email=?', (email,)).fetchone():
            print(f"  skip {first} {last} (already exists)")
            continue
        code = 'LIB' + uuid.uuid4().hex[:6].upper()
        start = date.today() - timedelta(days=365)
        expiry = date.today() + timedelta(days=days_to_expiry)
        conn.execute(
            'INSERT INTO members (member_code,first_name,last_name,email,phone,'
            'membership_start,membership_expiry,status) VALUES (?,?,?,?,?,?,?,?)',
            (code, first, last, email, phone,
             start.isoformat(), expiry.isoformat(), status)
        )
        print(f"  {first:<10} {last:<12} [{status}]  expires {expiry}")

    conn.commit()
    conn.close()
    print(f"\nDone. {books_added} books, {copies_added} copies, {len(MEMBERS)} members added.")


if __name__ == '__main__':
    run()
