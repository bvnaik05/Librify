"""Strands — the daily reading-themed word hunt.

Server side of the game: it serves a *fixed, hand-authored* puzzle per day (a
pure function of the date, so everyone gets the same board and it rolls over at
midnight), plus scoring, per-member statistics, reading streaks, daily rank and
leaderboards.

Puzzle model (mirrors NYT Strands exactly):
  * a 6x5 board of letters — every one of the 30 cells is used
  * one spangram that touches two opposite edges and ties the theme together
  * several other hidden theme words; words snake in all 8 directions and bend
  * the theme words + spangram *perfectly tile* the board — no filler letters,
    no path ever crosses or reuses a cell
  * a word is "found" only when the traced path spells its exact placement

The layouts are frozen data in strands_puzzles.STRANDS_PUZZLES, produced offline
by scripts/build_strands.py (a solver-assisted authoring tool) and re-verified
here at import. The daily coin + weekly points leaderboard are shared with the
other games through wordplay_service; the rich stats below live in their own
strands_completions table.
"""
from datetime import date, timedelta

from app.database import get_db
from app.services import wordplay_service
from app.services.strands_puzzles import STRANDS_PUZZLES

GRID_W, GRID_H = 6, 5
_EPOCH = date(2024, 1, 1)        # day 0 of the daily rotation


def _clean(word):
    return ''.join(ch for ch in word.upper() if 'A' <= ch <= 'Z')


# ── Perfect-tiling verifier ────────────────────────────────────────────────
# A bad layout must never reach a player, so every frozen puzzle is validated
# once at import: exact letters, 8-adjacent steps, no overlap, full coverage and
# a spanning spangram. This is the same contract scripts/build_strands.py emits.

def _verify(pz):
    w, h = pz['width'], pz['height']
    used = {}
    for e in pz['entries']:
        cells = [tuple(c) for c in e['cells']]
        if len(cells) != len(e['word']):
            raise ValueError(f"{pz['theme']}: {e['word']} length mismatch")
        for i, (r, c) in enumerate(cells):
            if pz['grid'][r][c] != e['word'][i]:
                raise ValueError(f"{pz['theme']}: {e['word']} letter mismatch at {(r, c)}")
            if (r, c) in used:
                raise ValueError(f"{pz['theme']}: overlap at {(r, c)} ({used[(r, c)]}/{e['word']})")
            used[(r, c)] = e['word']
            if i:
                pr, pc = cells[i - 1]
                if max(abs(pr - r), abs(pc - c)) != 1:
                    raise ValueError(f"{pz['theme']}: {e['word']} non-adjacent step at {(r, c)}")
    if len(used) != w * h:
        raise ValueError(f"{pz['theme']}: board not fully tiled ({len(used)}/{w * h})")
    # No crossings: a diagonal segment must not cross another on the opposite
    # diagonal of the same 2x2 block.
    segs, diags = set(), []
    for e in pz['entries']:
        cells = [tuple(c) for c in e['cells']]
        for i in range(1, len(cells)):
            a, b = cells[i - 1], cells[i]
            segs.add(frozenset({a, b}))
            if a[0] != b[0] and a[1] != b[1]:
                diags.append((a, b))
    for (r, c), (nr, nc) in diags:
        if frozenset({(r, nc), (nr, c)}) in segs:
            raise ValueError(f"{pz['theme']}: crossing near {(r, c)}-{(nr, nc)}")
    sp = next(e for e in pz['entries'] if e['spangram'])
    rows = {r for r, _ in (tuple(c) for c in sp['cells'])}
    cols = {c for _, c in (tuple(c) for c in sp['cells'])}
    if not ((0 in rows and h - 1 in rows) or (0 in cols and w - 1 in cols)):
        raise ValueError(f"{pz['theme']}: spangram does not span")


for _pz in STRANDS_PUZZLES:
    _verify(_pz)


# ── Daily puzzle ───────────────────────────────────────────────────────────

def _pick(date_str):
    d = date.fromisoformat(date_str)
    return STRANDS_PUZZLES[(d - _EPOCH).days % len(STRANDS_PUZZLES)]


def generate(date_str):
    """Return the day's fixed puzzle (deterministic by date). The payload the
    API and client share: the grid plus every word's exact cell path, so the
    client can validate traces instantly and reveal a word for the hint system.
    The spangram is always the first entry."""
    if not STRANDS_PUZZLES:
        return None
    pz = _pick(date_str)
    entries = [{
        'word': e['word'],
        'cells': [list(c) for c in e['cells']],
        'spangram': e['spangram'],
    } for e in pz['entries']]
    spangram = next(e['word'] for e in entries if e['spangram'])
    return {
        'date': date_str,
        'theme': pz['theme'],
        'why': pz['why'],
        'width': pz['width'],
        'height': pz['height'],
        'grid': [list(row) for row in pz['grid']],
        'spangram': spangram,
        'spangram_length': len(spangram),
        'words': entries,
        'total_words': len(entries),
    }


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
