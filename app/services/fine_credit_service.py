"""
Fee-waiver credit — Wordplay vouchers reduce real fines, coupon-style.

A member's "waiver wallet" is the rupees of unused voucher credit
(game_vouchers.credit_remaining, summed over Active vouchers). That credit is
spent to reduce fines two ways:

  • against standing Unpaid fine rows  — apply_member_credit(), e.g. from the
    portal, partially waiving (fines.waived) or fully clearing them ('Waived');
  • at the return desk                 — circulation_service.return_book() pulls
    from the wallet to shrink the amount the member has to hand over.

Every rupee applied is logged in fine_waivers for a Swiggy-style "credit
applied" history the member can see.
"""
from app.database import get_db

_EPS = 1e-6


def wallet_balance(member_id):
    """Unused waiver credit, in rupees."""
    db = get_db()
    row = db.execute(
        "SELECT COALESCE(SUM(credit_remaining), 0) AS bal "
        "FROM game_vouchers WHERE member_id = ? AND status = 'Active'",
        (member_id,)
    ).fetchone()
    return round(row['bal'] or 0, 2)


def outstanding_fines(member_id):
    """Standing unpaid fines with their remaining payable (amount - waived)."""
    db = get_db()
    rows = db.execute('''
        SELECT f.id, f.amount, f.waived, ROUND(f.amount - f.waived, 2) AS payable,
               f.fine_type, b.title
        FROM fines f
        JOIN book_returns br ON f.return_id = br.id
        JOIN book_issues bi  ON br.issue_id = bi.id
        JOIN copies c        ON bi.copy_id = c.id
        JOIN books b         ON c.book_id = b.id
        WHERE f.member_id = ? AND f.status = 'Unpaid'
        ORDER BY br.return_date, f.id
    ''', (member_id,)).fetchall()
    return [dict(r) for r in rows]


def outstanding_total(member_id):
    db = get_db()
    row = db.execute(
        "SELECT COALESCE(SUM(amount - waived), 0) AS t "
        "FROM fines WHERE member_id = ? AND status = 'Unpaid'",
        (member_id,)
    ).fetchone()
    return round(row['t'] or 0, 2)


def spend(member_id, amount, fine_id=None, note='waiver'):
    """Draw `amount` rupees from the wallet (oldest Active voucher first),
    logging each draw in fine_waivers against `fine_id`. Returns rupees actually
    spent (capped at the wallet balance). Does NOT commit — the caller owns the
    transaction so wallet + fine changes commit together."""
    if amount <= _EPS:
        return 0.0
    db = get_db()
    vouchers = db.execute(
        "SELECT id, credit_remaining FROM game_vouchers "
        "WHERE member_id = ? AND status = 'Active' AND credit_remaining > 0 "
        "ORDER BY created_at, id", (member_id,)
    ).fetchall()

    remaining = round(amount, 2)
    spent = 0.0
    for v in vouchers:
        if remaining <= _EPS:
            break
        take = round(min(v['credit_remaining'], remaining), 2)
        if take <= _EPS:
            continue
        new_rem = round(v['credit_remaining'] - take, 2)
        db.execute(
            "UPDATE game_vouchers SET credit_remaining = ?, status = ? WHERE id = ?",
            (new_rem, 'Redeemed' if new_rem <= _EPS else 'Active', v['id'])
        )
        db.execute(
            "INSERT INTO fine_waivers (member_id, fine_id, voucher_id, amount, note) "
            "VALUES (?, ?, ?, ?, ?)", (member_id, fine_id, v['id'], take, note)
        )
        remaining = round(remaining - take, 2)
        spent = round(spent + take, 2)
    return spent


def apply_member_credit(member_id, commit=True):
    """Apply available wallet credit to the member's standing unpaid fines,
    oldest first. Partial waivers reduce `waived`; fully covered fines flip to
    'Waived'. Returns a summary of what was applied."""
    db = get_db()
    applied = 0.0
    waivers = []
    for f in outstanding_fines(member_id):
        if wallet_balance(member_id) <= _EPS:
            break
        payable = f['payable']
        if payable <= _EPS:
            continue
        got = spend(member_id, payable, fine_id=f['id'], note='Voucher waiver')
        if got <= _EPS:
            break
        new_waived = round(f['waived'] + got, 2)
        fully = new_waived >= f['amount'] - _EPS
        db.execute(
            "UPDATE fines SET waived = ?, status = ? WHERE id = ?",
            (new_waived, 'Waived' if fully else 'Unpaid', f['id'])
        )
        applied = round(applied + got, 2)
        waivers.append({'fine_id': f['id'], 'title': f['title'],
                        'amount': got, 'fully': fully})
    if commit:
        db.commit()
    return {
        'applied': applied,
        'waivers': waivers,
        'wallet_balance': wallet_balance(member_id),
        'outstanding': outstanding_total(member_id),
    }


def waiver_history(member_id, limit=10):
    db = get_db()
    rows = db.execute('''
        SELECT fw.amount, fw.note, fw.created_at, b.title
        FROM fine_waivers fw
        LEFT JOIN fines f     ON fw.fine_id = f.id
        LEFT JOIN book_returns br ON f.return_id = br.id
        LEFT JOIN book_issues bi  ON br.issue_id = bi.id
        LEFT JOIN copies c        ON bi.copy_id = c.id
        LEFT JOIN books b         ON c.book_id = b.id
        WHERE fw.member_id = ?
        ORDER BY fw.created_at DESC LIMIT ?
    ''', (member_id, limit)).fetchall()
    return [dict(r) for r in rows]


def total_saved(member_id):
    db = get_db()
    row = db.execute(
        "SELECT COALESCE(SUM(amount), 0) AS t FROM fine_waivers WHERE member_id = ?",
        (member_id,)
    ).fetchone()
    return round(row['t'] or 0, 2)
