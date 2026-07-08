"""
Seeds realistic issue/return history with past dates to test fine logic.
Fine rates: overdue = Rs 5/day, damage Fair = Rs 50, damage Poor = Rs 150.

Scenarios:
  1. Returned on time,  Good     -> no fine
  2. Returned 6d late,  Good     -> Rs 30  overdue
  3. Returned 10d late, Fair     -> Rs 50  overdue + Rs 50  damage = Rs 100
  4. Returned 20d late, Poor     -> Rs 100 overdue + Rs 150 damage = Rs 250
  5. Returned on time,  Poor     -> Rs 150 damage only
  6. Returned 15d late, Good     -> Rs 75  overdue  (fine paid)
  7. Returned 3d late,  Fair     -> Rs 15  overdue + Rs 50  damage = Rs 65 (paid)
  8. Still active, NOT overdue   -> no fine yet
  9. Still active, overdue 9d    -> no fine yet (not returned)
 10. Returned 30d late, Poor     -> Rs 150 overdue + Rs 150 damage = Rs 300
"""

import sqlite3
from datetime import date, timedelta

DB = 'librify.db'
FINE_PER_DAY  = 5
FINE_FAIR     = 50
FINE_POOR     = 150
ADMIN         = 1   # issued_by / processed_by

# (member_id, copy_id, issue_days_ago, loan_days, return_days_ago, return_cond, pay_fine)
# return_days_ago=None  means still active (not returned)
# original copy condition assumed Good for all
SCENARIOS = [
    # mid  copy  issued_ago  loan  returned_ago  cond    pay
    (14,   825,  40,         14,   20,           "Good", False),   # 1  on time, no fine
    (15,   831,  50,         14,   30,           "Good", False),   # 2  6d late, Rs 30
    (16,   834,  45,         14,   17,           "Fair", False),   # 3  14d loan, returned same day due, fair cond -> Rs 50 damage
    (17,   604,  60,         14,   26,           "Poor", False),   # 4  20d late + poor -> Rs 100+150=250
    (18,   607,  30,         14,   16,           "Poor", False),   # 5  on time, Poor  -> Rs 150 damage
    (19,   578,  55,         14,   25,           "Good", True),    # 6  16d late, Rs 80, PAID
    (20,   717,  35,         14,   18,           "Fair", True),    # 7  3d late + fair -> Rs 15+50=65, PAID
    (21,   879,  10,         14,   None,         "Good", False),   # 8  still active, not overdue
    (22,   915,  25,         14,   None,         "Good", False),   # 9  still active, 11d overdue
    (23,   868,  70,         14,   10,           "Poor", False),   # 10 46d late + poor -> Rs 230+150=380
    # A couple more with different members
    (14,   602,  80,         14,   55,           "Fair", False),   # 11 11d late + fair -> Rs 55+50=105
    (15,   500,  90,         14,   70,           "Good", True),    # 12 6d late -> Rs 30, PAID
]


def days_ago(n):
    return (date.today() - timedelta(days=n)).isoformat()

def today():
    return date.today().isoformat()


def run():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')

    print(f"{'#':<3} {'Member':<18} {'Book copy':<8} {'Issued':<12} {'Due':<12} {'Returned':<12} {'Cond':<6} {'Fine':>8}  {'Paid'}")
    print('-' * 100)

    for i, (mid, copy_id, issued_ago, loan, returned_ago, ret_cond, pay) in enumerate(SCENARIOS, 1):

        # Validate copy is still Available (skip if already used)
        copy = conn.execute('SELECT * FROM copies WHERE id=?', (copy_id,)).fetchone()
        if copy['status'] != 'Available':
            print(f"  [{i:2d}] copy #{copy_id} already {copy['status']}, skipping")
            continue

        member = conn.execute('SELECT first_name, last_name FROM members WHERE id=?', (mid,)).fetchone()
        name = f"{member['first_name']} {member['last_name']}"

        issue_date = days_ago(issued_ago)
        due_date   = (date.today() - timedelta(days=issued_ago) + timedelta(days=loan)).isoformat()

        # Insert issue
        cur = conn.execute('''
            INSERT INTO book_issues (copy_id, member_id, issued_by, issue_date, due_date, status)
            VALUES (?, ?, ?, ?, ?, 'Active')
        ''', (copy_id, mid, ADMIN, issue_date, due_date))
        issue_id = cur.lastrowid

        # Mark copy as Issued
        conn.execute("UPDATE copies SET status='Issued' WHERE id=?", (copy_id,))
        conn.execute('''UPDATE books SET available_copies = available_copies - 1
                        WHERE id = (SELECT book_id FROM copies WHERE id=?)''', (copy_id,))

        total_fine = 0
        overdue_fine = 0
        damage_fine = 0
        return_date_str = '—'

        if returned_ago is not None:
            return_date = date.today() - timedelta(days=returned_ago)
            return_date_str = return_date.isoformat()
            due = date.fromisoformat(due_date)

            # Overdue fine
            if return_date > due:
                overdue_days = (return_date - due).days
                overdue_fine = overdue_days * FINE_PER_DAY

            # Damage fine (original condition = Good)
            orig_cond = copy['condition']  # use actual DB condition
            cond_rank = {'Good': 0, 'Fair': 1, 'Poor': 2}
            if cond_rank.get(ret_cond, 0) > cond_rank.get(orig_cond, 0):
                damage_fine = FINE_POOR if ret_cond == 'Poor' else FINE_FAIR

            total_fine = overdue_fine + damage_fine

            # Insert return
            ret_cur = conn.execute('''
                INSERT INTO book_returns (issue_id, return_date, condition_at_return, processed_by, notes)
                VALUES (?, ?, ?, ?, ?)
            ''', (issue_id, return_date_str, ret_cond, ADMIN,
                  f"Overdue {overdue_fine>0} | Damage {damage_fine>0}"))
            return_id = ret_cur.lastrowid

            # Mark issue as Returned
            conn.execute("UPDATE book_issues SET status='Returned' WHERE id=?", (issue_id,))

            # Restore copy to Available
            conn.execute("UPDATE copies SET status='Available', condition=? WHERE id=?",
                         (ret_cond, copy_id))
            conn.execute('''UPDATE books SET available_copies = available_copies + 1
                            WHERE id = (SELECT book_id FROM copies WHERE id=?)''', (copy_id,))

            # Insert fines
            if overdue_fine > 0:
                conn.execute('''INSERT INTO fines (return_id, member_id, fine_type, amount, status)
                                VALUES (?, ?, 'Overdue', ?, ?)''',
                             (return_id, mid, overdue_fine, 'Paid' if pay else 'Unpaid'))
                if pay:
                    conn.execute('''UPDATE fines SET paid_date=?, collected_by=?
                                    WHERE rowid=last_insert_rowid()''', (today(), ADMIN))

            if damage_fine > 0:
                conn.execute('''INSERT INTO fines (return_id, member_id, fine_type, amount, status)
                                VALUES (?, ?, 'Damage', ?, ?)''',
                             (return_id, mid, damage_fine, 'Paid' if pay else 'Unpaid'))
                if pay:
                    conn.execute('''UPDATE fines SET paid_date=?, collected_by=?
                                    WHERE rowid=last_insert_rowid()''', (today(), ADMIN))

        fine_str = f'Rs {total_fine}' if total_fine else '—'
        paid_str = 'PAID' if (pay and total_fine > 0) else ('unpaid' if total_fine > 0 else '')
        print(f"[{i:2d}] {name:<18} copy#{copy_id:<6} {issue_date}  {due_date}  {return_date_str:<12} {ret_cond:<6} {fine_str:>8}  {paid_str}")

    conn.commit()
    conn.close()

    # Summary
    conn2 = sqlite3.connect(DB)
    conn2.row_factory = sqlite3.Row
    unpaid = conn2.execute("SELECT SUM(amount) as t, COUNT(*) as c FROM fines WHERE status='Unpaid'").fetchone()
    paid   = conn2.execute("SELECT SUM(amount) as t, COUNT(*) as c FROM fines WHERE status='Paid'").fetchone()
    active = conn2.execute("SELECT COUNT(*) as c FROM book_issues WHERE status='Active'").fetchone()
    print(f"\nActive issues : {active['c']}")
    print(f"Unpaid fines  : {unpaid['c']} records, total Rs {unpaid['t'] or 0:.0f}")
    print(f"Paid fines    : {paid['c']} records, total Rs {paid['t'] or 0:.0f}")
    conn2.close()


if __name__ == '__main__':
    run()
