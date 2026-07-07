"""Strands — the daily reading-themed word hunt.

Server side of the game: a deterministic puzzle generator (a pure function of
the date, so everyone gets the same board and it rolls over at midnight), plus
scoring, per-member statistics, reading streaks, daily rank and leaderboards.

Puzzle model (mirrors NYT Strands, original content):
  * a 6x8 board of letters
  * one spangram that spans the board edge-to-edge and ties the theme together
  * several other hidden theme words
  * a word is "found" only when the traced path matches its exact placement

Content lives in strands_content.THEME_PACKS. The daily coin + weekly points
leaderboard are shared with the other games through wordplay_service; the rich
stats below live in their own strands_completions table.
"""
import hashlib
import random
from datetime import date, timedelta

from app.database import get_db
from app.services import wordplay_service
from app.services.strands_content import THEME_PACKS

GRID_W, GRID_H = 6, 8

_VOWELS = 'AAEEIIOOUU'
_CONSONANTS = 'BCDFGHJKLMNPQRSTVWXYZ'

# Short, generic filler words used to soak up any board cells left over once the
# theme words and spangram are placed — so every tile spells something real
# instead of a random, unusable letter.
_FILLER_WORDS = [
    'CAT', 'DOG', 'SUN', 'SEA', 'TREE', 'LEAF', 'BIRD', 'FISH', 'STAR', 'MOON',
    'RAIN', 'WIND', 'FIRE', 'SNOW', 'LAKE', 'HILL', 'ROAD', 'GATE', 'DOOR', 'ROOM',
    'LAMP', 'BOOK', 'PAGE', 'WORD', 'TALE', 'SONG', 'TUNE', 'BELL', 'ROSE', 'VINE',
    'CORN', 'RICE', 'MILK', 'HAND', 'FOOT', 'HEAD', 'EYES', 'RIVER', 'STONE', 'CLOUD',
    'BREAD', 'HONEY', 'APPLE', 'GRAPE', 'CHAIR', 'TABLE', 'CANDLE', 'WINTER', 'SUMMER',
]
# Last-resort 2-letter real words for the odd 1-2 cell gap the words above can't
# reach (isolated corners) — still a real word, never a bare random letter.
_FILLER_WORDS_SHORT = ['AN', 'TO', 'OF', 'IN', 'AT', 'ON', 'IS', 'IT', 'OR', 'BY', 'SO', 'GO', 'NO', 'UP']


# ── Deterministic RNG ──────────────────────────────────────────────────────

def _seeded_rng(date_str, salt='strands'):
    h = hashlib.sha256(f'{date_str}:{salt}'.encode()).hexdigest()
    return random.Random(int(h[:16], 16))


def _clean(word):
    return ''.join(ch for ch in word.upper() if 'A' <= ch <= 'Z')


# ── Placement primitives ───────────────────────────────────────────────────

def _neighbours(rng, r, c, w, h):
    # Orthogonal moves only (no diagonals). Diagonal snaking let two unrelated
    # words' paths cross through the same 2x2 block, which read as one word
    # visually overlapping another — confusing, and no worse a puzzle without it.
    opts = [(r + dr, c + dc)
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
            if 0 <= r + dr < h and 0 <= c + dc < w]
    rng.shuffle(opts)
    return opts


def _extend(rng, grid, word, idx, path, w, h, on_end=None):
    """Backtracking snake: lay word[idx:] onto empty neighbours. If on_end is
    given (spangram), the final cell must satisfy it — that's what forces the
    spangram to touch the opposite edge."""
    if idx == len(word):
        return on_end is None or on_end(*path[-1])
    r, c = path[-1]
    for nr, nc in _neighbours(rng, r, c, w, h):
        if grid[nr][nc] is None:
            grid[nr][nc] = word[idx]
            path.append((nr, nc))
            if _extend(rng, grid, word, idx + 1, path, w, h, on_end):
                return True
            path.pop()
            grid[nr][nc] = None
    return False


def _place_word(rng, grid, word, w, h, starts=None, on_end=None):
    """Try to drop `word` somewhere on the grid. `starts` restricts the first
    cell (used to anchor the spangram to a starting edge)."""
    if starts is None:
        starts = [(r, c) for r in range(h) for c in range(w) if grid[r][c] is None]
        rng.shuffle(starts)
    for sr, sc in starts:
        if grid[sr][sc] is not None:
            continue
        grid[sr][sc] = word[0]
        path = [(sr, sc)]
        if _extend(rng, grid, word, 1, path, w, h, on_end):
            return path
        path.clear()
        grid[sr][sc] = None
    return None


def _place_spangram(rng, grid, word, w, h):
    """Place the spangram so it touches two opposite edges. Vertical when the
    word is long enough to cross all rows, else horizontal across the columns."""
    if len(word) >= h:                       # top row → bottom row
        starts = [(0, c) for c in range(w)]
        on_end = lambda r, c: r == h - 1
    elif len(word) >= w:                     # left col → right col
        starts = [(r, 0) for r in range(h)]
        on_end = lambda r, c: c == w - 1
    else:
        return None                          # too short to span
    rng.shuffle(starts)
    return _place_word(rng, grid, word, w, h, starts=starts, on_end=on_end)


def _filler(rng):
    return rng.choice(_VOWELS) if rng.random() < 0.42 else rng.choice(_CONSONANTS)


# ── Daily puzzle ───────────────────────────────────────────────────────────

def generate(date_str):
    """Build the day's puzzle deterministically. Returns a dict the API and
    client share (grid + every word's exact cell path). Tries packs in a
    date-seeded order and simply skips any it can't place, so a day always
    yields a valid board."""
    rng = _seeded_rng(date_str)
    packs = list(THEME_PACKS)
    rng.shuffle(packs)

    for pack in packs:
        span = _clean(pack['spangram'])
        words = [_clean(x) for x in pack['words']]
        if len(span) < GRID_W or any(len(x) < 3 for x in words):
            continue

        for _ in range(80):                  # placement attempts for this pack
            grid = [[None] * GRID_W for _ in range(GRID_H)]
            placements = {}

            sp = _place_spangram(rng, grid, span, GRID_W, GRID_H)
            if not sp:
                continue
            placements[span] = sp

            ok = True
            for word in sorted(words, key=len, reverse=True):
                p = _place_word(rng, grid, word, GRID_W, GRID_H)
                if not p:
                    ok = False
                    break
                placements[word] = p
            if not ok:
                continue

            # Soak up leftover cells with more real (non-theme) words rather
            # than lone random letters, so nothing on the board is unusable.
            # Several passes: placing a word can open up new isolated gaps that
            # a *different*, shorter word now fits into.
            def _empty_remains():
                return any(grid[r][c] is None for r in range(GRID_H) for c in range(GRID_W))

            for _pass in range(3):
                if not _empty_remains():
                    break
                candidates = list(_FILLER_WORDS)
                rng.shuffle(candidates)
                for fw in candidates:
                    if not _empty_remains():
                        break
                    _place_word(rng, grid, fw, GRID_W, GRID_H)

            while _empty_remains():
                placed_any = False
                for fw in _FILLER_WORDS_SHORT:
                    if not _empty_remains():
                        break
                    if _place_word(rng, grid, fw, GRID_W, GRID_H):
                        placed_any = True
                if not placed_any:
                    break

            for r in range(GRID_H):
                for c in range(GRID_W):
                    if grid[r][c] is None:
                        grid[r][c] = _filler(rng)

            entries = [{
                'word': span, 'cells': [list(c) for c in placements[span]], 'spangram': True,
            }] + [{
                'word': word, 'cells': [list(c) for c in placements[word]], 'spangram': False,
            } for word in words]

            return {
                'date': date_str,
                'theme': pack['theme'],
                'why': pack['why'],
                'width': GRID_W,
                'height': GRID_H,
                'grid': grid,
                'spangram': span,
                'spangram_length': len(span),
                'words': entries,
                'total_words': len(entries),
            }

    return None


def public_puzzle(date_str):
    """The payload sent to the browser. Includes each word's cell path so the
    client can validate traces instantly and glow a word for the hint system."""
    p = generate(date_str)
    if not p:
        return None
    return {
        'theme': p['theme'], 'why': p['why'],
        'width': p['width'], 'height': p['height'], 'grid': p['grid'],
        'spangram_length': p['spangram_length'], 'total_words': p['total_words'],
        'entries': p['words'],
    }


# ── Scoring + completion record ────────────────────────────────────────────

def _record_completion(member_id, date_str, completed, words_found, total_words,
                       hints_used, time_seconds):
    """One immutable row per member per day (first submit wins)."""
    db = get_db()
    db.execute('''
        INSERT OR IGNORE INTO strands_completions
            (member_id, play_date, completed, words_found, total_words,
             hints_used, time_seconds)
        VALUES (?,?,?,?,?,?,?)
    ''', (member_id, date_str, 1 if completed else 0, words_found, total_words,
          hints_used, time_seconds))
    db.commit()


def submit(member_id, date_str, found_words, time_seconds, hints_used):
    """Score a submitted play, award the daily coin (shared economy) and record
    the detailed completion. Returns everything the end screen needs."""
    puzzle = generate(date_str)
    if not puzzle:
        raise ValueError('No puzzle for today')

    theme_words = {e['word'] for e in puzzle['words']}
    spangram = puzzle['spangram']
    found = {_clean(w) for w in (found_words or [])} & theme_words
    words_found = len(found)
    completed = found >= theme_words

    time_seconds = max(0, int(time_seconds or 0))
    hints_used = max(0, int(hints_used or 0))

    score = 100 * words_found + (300 if spangram in found else 0) + (500 if completed else 0)

    # Daily coin + weekly points leaderboard (idempotent per day).
    result = wordplay_service.record_play(member_id, 'strands', score)
    _record_completion(member_id, date_str, completed, words_found,
                       len(theme_words), hints_used, time_seconds)

    return {
        **result,
        'completed': completed,
        'words_found': words_found,
        'total_words': len(theme_words),
        'completion_pct': round(words_found / len(theme_words) * 100) if theme_words else 0,
        'daily_rank': daily_rank(member_id, date_str),
        'stats': member_stats(member_id),
    }


# ── Statistics + streaks ───────────────────────────────────────────────────

def _completed_dates(member_id):
    db = get_db()
    rows = db.execute(
        "SELECT play_date FROM strands_completions "
        "WHERE member_id=? AND completed=1 ORDER BY play_date",
        (member_id,)
    ).fetchall()
    return [r['play_date'] for r in rows]


def _streaks(dates):
    """(current, longest) run of consecutive calendar days completed. The
    current streak counts back from today; a puzzle solved yesterday but not yet
    today still keeps the streak alive."""
    if not dates:
        return 0, 0
    days = sorted({date.fromisoformat(d) for d in dates})
    longest = run = 1
    for prev, cur in zip(days, days[1:]):
        run = run + 1 if (cur - prev).days == 1 else 1
        longest = max(longest, run)

    today = date.today()
    current = 0
    if days[-1] in (today, today - timedelta(days=1)):
        current = 1
        cursor = days[-1]
        for d in reversed(days[:-1]):
            if (cursor - d).days == 1:
                current += 1
                cursor = d
            else:
                break
    return current, longest


def member_stats(member_id):
    db = get_db()
    rows = db.execute(
        "SELECT completed, words_found, total_words, hints_used, time_seconds "
        "FROM strands_completions WHERE member_id=?",
        (member_id,)
    ).fetchall()

    played = len(rows)
    done = [r for r in rows if r['completed']]
    times = [r['time_seconds'] for r in done if r['time_seconds']]
    current, longest = _streaks(_completed_dates(member_id))

    return {
        'games_played': played,
        'games_completed': len(done),
        'completion_rate': round(len(done) / played * 100) if played else 0,
        'avg_solve_time': round(sum(times) / len(times)) if times else None,
        'best_time': min(times) if times else None,
        'avg_hints': round(sum(r['hints_used'] for r in done) / len(done), 1) if done else 0,
        'current_streak': current,
        'longest_streak': longest,
    }


def daily_rank(member_id, date_str):
    """1-based rank among today's *completed* solvers, fastest first. None if the
    member hasn't completed today."""
    db = get_db()
    me = db.execute(
        "SELECT time_seconds FROM strands_completions "
        "WHERE member_id=? AND play_date=? AND completed=1",
        (member_id, date_str)
    ).fetchone()
    if not me:
        return None
    faster = db.execute(
        "SELECT COUNT(*) AS c FROM strands_completions "
        "WHERE play_date=? AND completed=1 AND time_seconds IS NOT NULL "
        "AND time_seconds < ?",
        (date_str, me['time_seconds'])
    ).fetchone()['c']
    return faster + 1


def leaderboard(member_id=None, date_str=None):
    """Several boards in one call: today's fastest solvers, the longest current
    reading streaks, and the all-time most puzzles solved."""
    db = get_db()
    date_str = date_str or date.today().isoformat()

    fastest_rows = db.execute('''
        SELECT sc.member_id, m.first_name || ' ' || m.last_name AS name, m.avatar_url,
               sc.time_seconds, sc.hints_used
        FROM strands_completions sc JOIN members m ON m.id = sc.member_id
        WHERE sc.play_date=? AND sc.completed=1 AND sc.time_seconds IS NOT NULL
        ORDER BY sc.time_seconds ASC, sc.hints_used ASC
        LIMIT 20
    ''', (date_str,)).fetchall()
    fastest = [{'rank': i + 1, 'member_id': r['member_id'], 'name': r['name'],
                'avatar_url': r['avatar_url'], 'time_seconds': r['time_seconds'],
                'hints_used': r['hints_used']} for i, r in enumerate(fastest_rows)]

    solved_rows = db.execute('''
        SELECT sc.member_id, m.first_name || ' ' || m.last_name AS name, m.avatar_url,
               COUNT(*) AS solved
        FROM strands_completions sc JOIN members m ON m.id = sc.member_id
        WHERE sc.completed=1
        GROUP BY sc.member_id ORDER BY solved DESC LIMIT 20
    ''').fetchall()
    most_solved = [{'rank': i + 1, 'member_id': r['member_id'], 'name': r['name'],
                    'avatar_url': r['avatar_url'], 'solved': r['solved']}
                   for i, r in enumerate(solved_rows)]

    # Current streaks are computed in Python (calendar-aware), then ranked.
    streak_players = []
    for r in db.execute('''
        SELECT DISTINCT sc.member_id, m.first_name || ' ' || m.last_name AS name, m.avatar_url
        FROM strands_completions sc JOIN members m ON m.id = sc.member_id
        WHERE sc.completed=1
    ''').fetchall():
        cur, _ = _streaks(_completed_dates(r['member_id']))
        if cur > 0:
            streak_players.append({'member_id': r['member_id'], 'name': r['name'],
                                   'avatar_url': r['avatar_url'], 'streak': cur})
    streak_players.sort(key=lambda x: x['streak'], reverse=True)
    streaks = [{'rank': i + 1, **p} for i, p in enumerate(streak_players[:20])]

    return {
        'date': date_str,
        'fastest': fastest,
        'streaks': streaks,
        'most_solved': most_solved,
        'me': daily_rank(member_id, date_str) if member_id else None,
    }
