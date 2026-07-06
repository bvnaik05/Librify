"""
Recommendation agent — nudges a member toward the next book to borrow.

Strategy (multi-armed-bandit style, 80/20):
  • Exploitation (80%): recommend a book close to the member's demonstrated
    taste — same category or author they already borrow from. Safe, high-hit.
  • Exploration (20%): recommend a book *outside* their usual shelves so their
    reading widens over time. Ranked by how popular the title is with other
    members, so the gamble is still a well-liked book.

The split is a per-request coin flip, not a fixed quota, so over many visits a
member sees roughly 80/20 while any single nudge stays a clean single pick.

New members (no borrowing history) have an empty taste profile, so every
candidate lands in the exploration pool — they simply get the most popular
available title, which is the sensible cold-start behaviour.

Only titles with a copy on the shelf right now (available_copies > 0) are ever
recommended: the whole point is a book the member can walk out with today, so
the nudge stays actionable and never points at something on loan.
"""
import random
from collections import Counter

from app.database import get_db

EXPLORE_RATIO = 0.2   # 20% exploration, 80% exploitation


def _weighted_pick(candidates):
    """Pick one candidate with probability proportional to its 'weight'."""
    weights = [c['weight'] for c in candidates]
    return random.choices(candidates, weights=weights, k=1)[0]


def get_recommendation(member_id, explore_ratio=EXPLORE_RATIO):
    """Return a single recommended book for `member_id`, or None if the
    catalogue has nothing available to suggest.

    Shape: {id, title, author, category_name, available_copies, reason, mode}
    where mode is 'exploit' | 'explore'.
    """
    db = get_db()

    # ── Taste profile from the member's whole borrowing history ──────────
    # One pass yields: what they've already had (never re-recommend) and how
    # often they reach for each category / author (their weights).
    history = db.execute('''
        SELECT b.id AS book_id, b.category_id, b.author
        FROM book_issues bi
        JOIN copies cp ON bi.copy_id = cp.id
        JOIN books b   ON cp.book_id = b.id
        WHERE bi.member_id = ?
    ''', (member_id,)).fetchall()

    borrowed_ids  = {h['book_id'] for h in history}
    cat_counts    = Counter(h['category_id'] for h in history if h['category_id'] is not None)
    author_counts = Counter((h['author'] or '').strip().lower() for h in history if h['author'])

    # Cold start: a member with no borrowing history has an empty taste profile,
    # so every candidate would fall into exploration (raw popularity). Seed the
    # profile from the genres/authors they picked at onboarding so their very
    # first nudges match stated taste. Once real history exists it dominates and
    # these seeds are ignored.
    if not history:
        prefs = db.execute('''
            SELECT pref_type, category_id, author
            FROM member_preferences WHERE member_id = ?
        ''', (member_id,)).fetchall()
        for p in prefs:
            if p['pref_type'] == 'category' and p['category_id'] is not None:
                cat_counts[p['category_id']] += 1
            elif p['pref_type'] == 'author' and p['author']:
                author_counts[p['author'].strip().lower()] += 1

    # ── Candidate pool: everything on the shelf right now ────────────────
    # popularity = lifetime issue count, used to rank exploration picks and to
    # break ties among equally-relevant exploitation picks.
    candidates = db.execute('''
        SELECT b.id, b.title, b.author, b.category_id, b.isbn, b.cover_id,
               cat.name AS category_name, b.available_copies,
               (SELECT COUNT(*) FROM book_issues bi2
                  JOIN copies c2 ON bi2.copy_id = c2.id
                 WHERE c2.book_id = b.id) AS popularity
        FROM books b
        LEFT JOIN categories cat ON b.category_id = cat.id
        WHERE b.available_copies > 0
    ''').fetchall()

    exploit, explore = [], []
    for row in candidates:
        if row['id'] in borrowed_ids:
            continue   # already read it — nothing to nudge
        book = dict(row)
        cat_hits    = cat_counts.get(book['category_id'], 0)
        author_hits = author_counts.get((book['author'] or '').strip().lower(), 0)

        if cat_hits or author_hits:
            # Closer to their taste (and, secondarily, more popular) = heavier.
            book['weight'] = 1 + cat_hits * 3 + author_hits * 5 + book['popularity'] * 0.1
            book['_author_match'] = author_hits > 0
            exploit.append(book)
        else:
            # Unknown territory — lean on crowd popularity so the gamble is safe.
            book['weight'] = 1 + book['popularity']
            explore.append(book)

    # ── The 80/20 coin flip ──────────────────────────────────────────────
    # Fall back to the other pool if the chosen one is empty (e.g. a brand-new
    # member has no exploit pool; a member who's read the whole catalogue's
    # worth of genres has no explore pool).
    go_explore = random.random() < explore_ratio
    if go_explore and explore:
        pick, mode = _weighted_pick(explore), 'explore'
    elif not go_explore and exploit:
        pick, mode = _weighted_pick(exploit), 'exploit'
    elif exploit:
        pick, mode = _weighted_pick(exploit), 'exploit'
    elif explore:
        pick, mode = _weighted_pick(explore), 'explore'
    else:
        return None

    return {
        'id': pick['id'],
        'title': pick['title'],
        'author': pick['author'],
        'category_name': pick['category_name'],
        'available_copies': pick['available_copies'],
        'isbn': pick['isbn'],
        'cover_id': pick['cover_id'],
        'mode': mode,
        'reason': _reason(pick, mode),
    }


def _reason(book, mode):
    """A short, human explanation for why this book is being nudged."""
    if mode == 'exploit':
        if book.get('_author_match'):
            return f"You've borrowed {book['author']} before"
        if book.get('category_name'):
            return f"Because you enjoy {book['category_name']}"
        return "Picked from your favourite shelves"
    # explore
    if book.get('popularity', 0) > 0:
        return "A popular read to widen your shelf"
    return "Something new to explore"
