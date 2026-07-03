"""
Wordplay — member-side daily mini-games. Fully offline & deterministic.

Two games, both generated from the library's own catalogue (no internet, no
LLM). The puzzle is a pure function of the date, so every member gets the same
board each day (fair leaderboard) and it changes automatically at midnight:

  • Odd Book  — Kahoot-style. 5 rounds, 4 books each, 3 share a category and 1
                doesn't; tap the outsider inside 7 seconds. Faster = more points.
  • Strands   — themed word-hunt (NYT-Strands style). A grid hides several theme
                words on snaking paths; trace them by tapping adjacent letters.

Coins: finishing a game awards 1 coin, once per game per day (enforced by the
game_plays UNIQUE constraint). Coins buy fee-waiver vouchers. Scores feed a
weekly leaderboard that resets every Monday.
"""
import hashlib
import random
import re
from collections import defaultdict
from datetime import date, timedelta

from app.database import get_db

# ── Economy ──────────────────────────────────────────────────────────────
COIN_PER_GAME = 1
ROUND_SECONDS = 7
ODDBOOK_ROUNDS = 5

VOUCHER_TIERS = {
    'Bronze': {'coins': 850,  'credit': 10.0},
    'Silver': {'coins': 2000, 'credit': 25.0},
    'Gold':   {'coins': 5000, 'credit': 50.0},
}

# A small, curated theme pack for Strands so the game can feature famous
# characters / protagonists that aren't stored in the catalogue. Shipped in
# code = works entirely offline, needs no staff upkeep. Words are letters-only,
# 4–8 chars so they place cleanly on the grid.
_CHARACTER_THEMES = [
    {'title': 'Down the Rabbit Hole', 'words': ['ALICE', 'RABBIT', 'QUEEN', 'HATTER', 'DINAH']},
    {'title': 'On Baker Street',      'words': ['HOLMES', 'WATSON', 'MORIARTY', 'HUDSON', 'ADLER']},
    {'title': 'Down in Maycomb',      'words': ['SCOUT', 'ATTICUS', 'BOO', 'JEM', 'FINCH']},
    {'title': 'Whale of a Tale',      'words': ['AHAB', 'ISHMAEL', 'QUEEQUEG', 'PEQUOD', 'STARBUCK']},
    {'title': 'Green Gables',         'words': ['ANNE', 'MARILLA', 'MATTHEW', 'DIANA', 'GILBERT']},
    {'title': 'Two Cities',          'words': ['CARTON', 'DARNAY', 'LUCIE', 'DEFARGE', 'MANETTE']},
    {'title': 'Wonders of Verne',     'words': ['NEMO', 'NAUTILUS', 'FOGG', 'AXEL', 'ARONNAX']},
    {'title': 'The Moors',            'words': ['HEATHCLIFF', 'CATHERINE', 'EARNSHAW', 'LINTON', 'NELLY']},
]


# ── Deterministic seeding ────────────────────────────────────────────────

def _rng(date_str, salt):
    """A per-day, per-game random stream — same date ⇒ same puzzle."""
    h = hashlib.sha256(f'{date_str}:{salt}'.encode()).hexdigest()
    return random.Random(int(h[:16], 16))


def _today():
    return date.today().isoformat()


def _week_start(d=None):
    """Monday of the given date's ISO week (leaderboard reset boundary)."""
    d = d or date.today()
    return (d - timedelta(days=d.weekday())).isoformat()


# ══════════════════════════════════════════════════════════════════════════
# GAME 1 — Odd Book
# ══════════════════════════════════════════════════════════════════════════

def generate_oddbook(date_str):
    """5 rounds of {four books, one from a different category}. Deterministic."""
    db = get_db()
    rows = db.execute('''
        SELECT b.id, b.title, b.author, c.name AS cat
        FROM books b JOIN categories c ON b.category_id = c.id
    ''').fetchall()

    by_cat = defaultdict(list)
    for r in rows:
        by_cat[r['cat']].append({'id': r['id'], 'title': r['title'], 'author': r['author']})

    big = sorted(c for c, v in by_cat.items() if len(v) >= 3)   # can supply the 3 same
    all_cats = sorted(by_cat)
    rng = _rng(date_str, 'oddbook')

    rounds = []
    used = set()
    for _ in range(ODDBOOK_ROUNDS):
        main = rng.choice(big)
        odd_cat = rng.choice([c for c in all_cats if c != main])

        pool_main = [b for b in by_cat[main] if b['id'] not in used]
        pool_odd = [b for b in by_cat[odd_cat] if b['id'] not in used]
        if len(pool_main) < 3:
            pool_main = by_cat[main]
        if not pool_odd:
            pool_odd = by_cat[odd_cat]

        three = rng.sample(pool_main, 3)
        odd = rng.choice(pool_odd)
        for b in three + [odd]:
            used.add(b['id'])

        options = three + [odd]
        rng.shuffle(options)
        rounds.append({
            'options': options,
            'answer_id': odd['id'],
            'main_category': main,
            'odd_category': odd_cat,
        })
    return rounds


def score_oddbook(date_str, answers):
    """Authoritatively score a submitted Odd Book play.

    answers: [{round, book_id, ms}] — ms is the time taken in that round.
    Correct = 200 base + up to 300 speed bonus (linear over the 7s window).
    """
    puzzle = generate_oddbook(date_str)
    total = 0
    details = []
    for i, rnd in enumerate(puzzle):
        given = next((a for a in answers if a.get('round') == i), None)
        correct = bool(given) and given.get('book_id') == rnd['answer_id']
        pts = 0
        if correct:
            ms = given.get('ms') or ROUND_SECONDS * 1000
            remaining = max(0, ROUND_SECONDS * 1000 - ms)
            pts = 200 + round(300 * remaining / (ROUND_SECONDS * 1000))
        total += pts
        details.append({'round': i, 'correct': correct, 'answer_id': rnd['answer_id'], 'points': pts})
    return total, details


# ══════════════════════════════════════════════════════════════════════════
# GAME 2 — Strands (themed word hunt)
# ══════════════════════════════════════════════════════════════════════════

_GRID_W, _GRID_H = 6, 8


def _catalogue_themes(db):
    """Themes derived from the catalogue itself (authors of a category), so the
    pool keeps growing as the library does."""
    themes = []
    rows = db.execute('''
        SELECT c.name AS cat, b.author
        FROM books b JOIN categories c ON b.category_id = c.id
    ''').fetchall()
    by_cat = defaultdict(set)
    for r in rows:
        surname = re.sub(r'[^A-Za-z]', '', (r['author'] or '').split()[-1] if r['author'] else '').upper()
        if 4 <= len(surname) <= 9:
            by_cat[r['cat']].add(surname)
    for cat, names in by_cat.items():
        names = sorted(names)
        if len(names) >= 4:
            themes.append({'title': f'Authors of {cat}', 'words': names})
    return themes


def _place_words(rng, words, w, h):
    """Place each word on a snaking 8-direction path, no cell reused. Returns
    (grid, placements) or None if a word couldn't be placed."""
    grid = [[None] * w for _ in range(h)]
    placements = {}

    def neighbours(r, c):
        opts = [(r + dr, c + dc)
                for dr in (-1, 0, 1) for dc in (-1, 0, 1)
                if not (dr == 0 and dc == 0)
                and 0 <= r + dr < h and 0 <= c + dc < w]
        rng.shuffle(opts)
        return opts

    def extend(word, idx, path):
        if idx == len(word):
            placements[word] = list(path)
            return True
        r, c = path[-1]
        for nr, nc in neighbours(r, c):
            if grid[nr][nc] is None:
                grid[nr][nc] = word[idx]
                path.append((nr, nc))
                if extend(word, idx + 1, path):
                    return True
                path.pop()
                grid[nr][nc] = None
        return False

    for word in sorted(words, key=len, reverse=True):
        starts = [(r, c) for r in range(h) for c in range(w) if grid[r][c] is None]
        rng.shuffle(starts)
        placed = False
        for sr, sc in starts:
            grid[sr][sc] = word[0]
            if extend(word, 1, [(sr, sc)]):
                placed = True
                break
            grid[sr][sc] = None
        if not placed:
            return None
    return grid, placements


def generate_strands(date_str):
    """Pick a theme (curated + catalogue), choose up to 5 words that fit the
    grid, place them, and fill the rest with letters. Deterministic per day."""
    db = get_db()
    rng = _rng(date_str, 'strands')
    themes = list(_CHARACTER_THEMES) + _catalogue_themes(db)
    rng.shuffle(themes)

    for theme in themes:
        # Keep words that fit the grid; take up to 5, biggest first so the
        # snaking placement has room.
        candidates = [w for w in theme['words'] if len(w) <= _GRID_W * _GRID_H // 6]
        candidates = sorted(set(candidates), key=len, reverse=True)[:5]
        if len(candidates) < 4:
            continue
        # A few placement attempts before giving up on this theme.
        for _ in range(6):
            result = _place_words(rng, candidates, _GRID_W, _GRID_H)
            if result:
                grid, _placements = result
                for r in range(_GRID_H):
                    for c in range(_GRID_W):
                        if grid[r][c] is None:
                            grid[r][c] = chr(rng.randint(ord('A'), ord('Z')))
                return {
                    'theme': theme['title'],
                    'grid': grid,
                    'words': sorted(candidates),
                    'width': _GRID_W,
                    'height': _GRID_H,
                }
    # Extremely unlikely fallback: an empty-ish board with no words.
    grid = [[chr(rng.randint(ord('A'), ord('Z'))) for _ in range(_GRID_W)] for _ in range(_GRID_H)]
    return {'theme': 'Mystery Shelf', 'grid': grid, 'words': [], 'width': _GRID_W, 'height': _GRID_H}


def score_strands(date_str, found_words):
    """Score a submitted Strands play. 200 per valid theme word found + a 500
    completion bonus for finding them all."""
    puzzle = generate_strands(date_str)
    valid = set(puzzle['words'])
    found = valid & {(w or '').upper() for w in found_words}
    total = 200 * len(found)
    if valid and found == valid:
        total += 500
    return total, {'found': sorted(found), 'total_words': len(valid)}


# ══════════════════════════════════════════════════════════════════════════
# Plays, coins, vouchers, leaderboard
# ══════════════════════════════════════════════════════════════════════════

def has_played(member_id, game, date_str=None):
    db = get_db()
    row = db.execute(
        'SELECT score FROM game_plays WHERE member_id=? AND game=? AND play_date=?',
        (member_id, game, date_str or _today())
    ).fetchone()
    return row['score'] if row else None


def record_play(member_id, game, score):
    """Store the day's play and award the daily coin. Returns a result dict.
    Idempotent per day — a second attempt is rejected (already played)."""
    db = get_db()
    date_str = _today()
    if has_played(member_id, game, date_str) is not None:
        return {'already_played': True, 'score': has_played(member_id, game, date_str),
                'coin_awarded': 0, 'balance': coin_balance(member_id)}
    db.execute(
        'INSERT INTO game_plays (member_id, game, play_date, score) VALUES (?,?,?,?)',
        (member_id, game, date_str, score)
    )
    db.execute(
        'INSERT INTO game_coins (member_id, delta, reason) VALUES (?,?,?)',
        (member_id, COIN_PER_GAME, f'{game} daily play')
    )
    db.commit()
    return {'already_played': False, 'score': score, 'coin_awarded': COIN_PER_GAME,
            'balance': coin_balance(member_id)}


def coin_balance(member_id):
    db = get_db()
    row = db.execute('SELECT COALESCE(SUM(delta),0) AS bal FROM game_coins WHERE member_id=?',
                     (member_id,)).fetchone()
    return row['bal']


def redeem_voucher(member_id, tier):
    """Spend coins on a fee-waiver voucher. The voucher's rupee value lands in
    the member's waiver wallet and is immediately applied to any standing unpaid
    fines (coupon-at-checkout style). Raises ValueError on bad tier or
    insufficient balance."""
    from app.services import fine_credit_service
    tier = (tier or '').capitalize()
    if tier not in VOUCHER_TIERS:
        raise ValueError('Unknown voucher tier')
    cost = VOUCHER_TIERS[tier]['coins']
    credit = VOUCHER_TIERS[tier]['credit']
    balance = coin_balance(member_id)
    if balance < cost:
        raise ValueError(f'Not enough coins — need {cost}, you have {balance}')
    db = get_db()
    db.execute('INSERT INTO game_coins (member_id, delta, reason) VALUES (?,?,?)',
               (member_id, -cost, f'{tier} voucher'))
    db.execute('''INSERT INTO game_vouchers (member_id, tier, coins_spent, fine_credit, credit_remaining)
                  VALUES (?,?,?,?,?)''', (member_id, tier, cost, credit, credit))
    db.commit()
    # Bank it, then spend it on anything currently owed.
    applied = fine_credit_service.apply_member_credit(member_id)
    return {
        'tier': tier,
        'fine_credit': credit,
        'balance': coin_balance(member_id),
        'applied_to_fines': applied['applied'],
        'wallet_balance': applied['wallet_balance'],
        'outstanding': applied['outstanding'],
    }


def my_vouchers(member_id):
    db = get_db()
    rows = db.execute('''SELECT tier, coins_spent, fine_credit, credit_remaining, status, created_at
                         FROM game_vouchers WHERE member_id=? ORDER BY created_at DESC''',
                      (member_id,)).fetchall()
    return [dict(r) for r in rows]


def weekly_leaderboard(limit=20, member_id=None):
    """Top members by total score this ISO week (Monday reset). Also returns the
    requesting member's own rank even if they're outside the top `limit`."""
    db = get_db()
    week = _week_start()
    rows = db.execute('''
        SELECT gp.member_id,
               m.first_name || ' ' || m.last_name AS name,
               m.avatar_url,
               SUM(gp.score) AS points,
               COUNT(*) AS games
        FROM game_plays gp
        JOIN members m ON m.id = gp.member_id
        WHERE gp.play_date >= ?
        GROUP BY gp.member_id
        ORDER BY points DESC, games DESC
    ''', (week,)).fetchall()

    board = [{'rank': i + 1, 'member_id': r['member_id'], 'name': r['name'],
              'avatar_url': r['avatar_url'], 'points': r['points'], 'games': r['games']}
             for i, r in enumerate(rows)]

    me = next((row for row in board if row['member_id'] == member_id), None) if member_id else None
    return {'week_start': week, 'top': board[:limit], 'me': me}


def summary(member_id):
    """Everything the Wordplay home needs in one call."""
    from app.services import fine_credit_service
    return {
        'balance': coin_balance(member_id),
        'played_today': {
            'oddbook': has_played(member_id, 'oddbook') is not None,
            'strands': has_played(member_id, 'strands') is not None,
        },
        'tiers': VOUCHER_TIERS,
        'vouchers': my_vouchers(member_id),
        'wallet_balance': fine_credit_service.wallet_balance(member_id),
        'outstanding_fines': fine_credit_service.outstanding_total(member_id),
        'total_saved': fine_credit_service.total_saved(member_id),
        'waiver_history': fine_credit_service.waiver_history(member_id),
    }
