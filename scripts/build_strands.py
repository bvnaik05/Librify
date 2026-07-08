"""Offline authoring aid for Strands puzzles.

Given curated theme packs (a fixed thematic spangram + a pool of candidate theme
words), this searches for a *perfect tiling* of a 6x8 board that mirrors NYT
Strands exactly:

  * every one of the 48 cells is used by exactly one word (no filler letters)
  * words snake in all 8 directions and may bend; paths never cross or reuse a cell
  * the spangram touches two opposite edges (spans the board)
  * minimum word length is 3

The output is *frozen data* (grid + exact cell path per word) written to
app/services/strands_puzzles.py. The runtime never generates — it serves these
verified layouts. This script is an authoring tool, run by hand until it finds a
clean layout for each pack.
"""
import itertools
import random
import sys
import time

W, H = 6, 5          # 6 columns, 5 rows  -> 30 cells (compact, fits without scroll)
N = W * H

# 8-directional neighbours (with diagonals), matching NYT Strands movement.
DIRS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def neighbours(r, c):
    for dr, dc in DIRS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < H and 0 <= nc < W:
            yield nr, nc


# ── Theme packs: fixed spangram + a generous candidate pool ─────────────────
# The builder chooses a subset of the pool whose letters + spangram total 48.
PACKS = [
    dict(theme='Epic Heroes', spangram='ODYSSEY',
         why='These heroes march through the Greek epics — none longer or more storied than the Odyssey.',
         pool=['ACHILLES', 'HECTOR', 'AENEAS', 'PARIS', 'PERSEUS', 'JASON',
               'AJAX', 'THESEUS', 'ULYSSES', 'HERCULES']),
    dict(theme='Gods of Olympus', spangram='OLYMPUS',
         why='Mount Olympus is the cloud-wreathed home of these Olympian gods.',
         pool=['ZEUS', 'HERA', 'ARES', 'ATHENA', 'APOLLO', 'HERMES', 'HADES',
               'ARTEMIS', 'DEMETER', 'HESTIA', 'POSEIDON']),
    dict(theme='Famous Detectives', spangram='DETECTIVE',
         why='Each is a celebrated fictional detective who cracks impossible cases.',
         pool=['HOLMES', 'POIROT', 'MARPLE', 'MORSE', 'WIMSEY', 'MAIGRET',
               'DUPIN', 'SPADE', 'COLUMBO']),
    dict(theme="The Bard's Players", spangram='SHAKESPEARE',
         why='Every one of these characters sprang from the pen of William Shakespeare.',
         pool=['HAMLET', 'MACBETH', 'OTHELLO', 'ROMEO', 'JULIET', 'LEAR',
               'IAGO', 'PUCK', 'VIOLA', 'PORTIA']),
    dict(theme='Fantasy Realms', spangram='FANTASY',
         why='Each is an unforgettable realm dreamed up in fantasy literature.',
         pool=['NARNIA', 'MORDOR', 'GONDOR', 'SHIRE', 'WESTEROS', 'HOGWARTS',
               'EARTHSEA', 'ROHAN', 'CAMELOT']),
    dict(theme='Book Genres', spangram='CATEGORIES',
         why='Browse any library and you sort its books into categories exactly like these.',
         pool=['MYSTERY', 'FANTASY', 'ROMANCE', 'HORROR', 'POETRY', 'DRAMA',
               'COMEDY', 'FABLE', 'THRILLER']),
    dict(theme="The Poet's Craft", spangram='METAPHOR',
         why='Sonnets, stanzas and the well-turned metaphor are the poet’s stock-in-trade.',
         pool=['SONNET', 'STANZA', 'RHYME', 'HAIKU', 'VERSE', 'RHYTHM',
               'IMAGERY', 'BALLAD', 'ELEGY']),
    dict(theme='In the Library', spangram='LIBRARIAN',
         why='The librarian keeps the shelves, the catalogue and the quiet reading in order.',
         pool=['SHELF', 'BORROW', 'CATALOG', 'QUIET', 'READING', 'VOLUME',
               'AUTHOR', 'FICTION', 'LENDING']),
]


def clean(w):
    return ''.join(ch for ch in w.upper() if 'A' <= ch <= 'Z')


# ── Partition feasibility prune ─────────────────────────────────────────────
def components(empty):
    """Connected (8-conn) empty regions -> list of sizes."""
    seen = set()
    sizes = []
    for cell in empty:
        if cell in seen:
            continue
        stack = [cell]
        seen.add(cell)
        size = 0
        while stack:
            r, c = stack.pop()
            size += 1
            for nb in neighbours(r, c):
                if nb in empty and nb not in seen:
                    seen.add(nb)
                    stack.append(nb)
        sizes.append(size)
    return sizes


def can_partition(sizes, lengths):
    """Can the remaining word lengths be grouped so each component is filled
    exactly? Necessary condition (a word stays inside one component)."""
    sizes = sorted(sizes, reverse=True)
    lengths = sorted(lengths, reverse=True)

    def fill(comp_idx, remaining):
        if comp_idx == len(sizes):
            return not remaining
        target = sizes[comp_idx]
        # choose a subset of `remaining` summing to target
        for combo_size in range(1, len(remaining) + 1):
            for combo in itertools.combinations(range(len(remaining)), combo_size):
                if sum(remaining[i] for i in combo) == target:
                    rest = [remaining[i] for i in range(len(remaining)) if i not in combo]
                    if fill(comp_idx + 1, rest):
                        return True
        return False

    if sum(sizes) != sum(lengths):
        return False
    return fill(0, lengths)


# ── Word placement (single word, 8-dir snake over empty cells) ──────────────
class Solver:
    def __init__(self, rng, node_budget):
        self.grid = [[None] * W for _ in range(H)]
        self.rng = rng
        self.budget = node_budget
        self.nodes = 0
        self.edges = set()   # frozenset({cellA, cellB}) for every placed segment

    def empty_set(self):
        return {(r, c) for r in range(H) for c in range(W) if self.grid[r][c] is None}

    def _paths_from(self, sr, sc, word, must_span=False):
        """Yield each valid placement of `word` starting at (sr, sc). Grid + edge
        state is applied while a path is yielded and cleaned up as the generator
        advances, so callers must not mutate the grid themselves."""
        if self.grid[sr][sc] is not None:
            return
        self.grid[sr][sc] = word[0]
        path = [(sr, sc)]
        yield from self._extend(word, 1, path, must_span)
        path.pop()
        self.grid[sr][sc] = None

    def _extend(self, word, idx, path, must_span):
        if idx == len(word):
            if not must_span or self._spans(path):
                yield list(path)
            return
        r, c = path[-1]
        nbs = list(neighbours(r, c))
        self.rng.shuffle(nbs)
        for nr, nc in nbs:
            if self.grid[nr][nc] is None:
                # Forbid crossings: a diagonal step may not cross an already-laid
                # segment on the other diagonal of the same 2x2 block (that reads
                # as one word crossing over another).
                if nr != r and nc != c and frozenset({(r, nc), (nr, c)}) in self.edges:
                    continue
                edge = frozenset({(r, c), (nr, nc)})
                self.grid[nr][nc] = word[idx]
                path.append((nr, nc))
                self.edges.add(edge)
                yield from self._extend(word, idx + 1, path, must_span)
                self.edges.discard(edge)
                path.pop()
                self.grid[nr][nc] = None

    @staticmethod
    def _spans(path):
        rows = {r for r, _ in path}
        cols = {c for _, c in path}
        return (0 in rows and H - 1 in rows) or (0 in cols and W - 1 in cols)

    def solve(self, spangram, words):
        """Place the spangram (spanning, first) then the words (longest first),
        filling the board exactly with no crossings. All grid + edge mutation
        happens inside the DFS (_paths_from / _extend); this driver never touches
        the grid, so state can never desync. Returns {word: path} or None."""
        order = [spangram] + sorted(words, key=len, reverse=True)
        placements = {}

        def place_from(i):
            if self.nodes > self.budget:
                raise TimeoutError
            if i == len(order):
                return True
            # prune: empty regions must still be partitionable by remaining words
            remaining_lens = [len(order[j]) for j in range(i, len(order))]
            if not can_partition(components(self.empty_set()), remaining_lens):
                return False
            word = order[i]
            must_span = (i == 0)
            starts = list(self.empty_set())
            self.rng.shuffle(starts)
            for sr, sc in starts:
                for path in self._paths_from(sr, sc, word, must_span):
                    self.nodes += 1
                    placements[word] = list(path)
                    if place_from(i + 1):
                        return True
                    del placements[word]
                    if self.nodes > self.budget:
                        raise TimeoutError
            return False

        if place_from(0):
            return placements
        return None


def choose_subset(spangram, pool, target=N, min_words=4, max_words=7):
    """All pool subsets whose letters + spangram == target (48)."""
    need = target - len(spangram)
    pool = [clean(w) for w in pool]
    combos = []
    for k in range(min_words, max_words + 1):
        for combo in itertools.combinations(pool, k):
            if sum(len(w) for w in combo) == need and len(set(combo)) == k:
                combos.append(list(combo))
    return combos


def build_pack(pack, seeds=200, node_budget=250000):
    spangram = clean(pack['spangram'])
    subsets = choose_subset(spangram, pack['pool'], min_words=3, max_words=6)
    if not subsets:
        print(f"  ! no subset of pool sums to {N - len(spangram)} letters")
        return None
    rng_master = random.Random(hash(pack['theme']) & 0xffffffff)
    rng_master.shuffle(subsets)
    for words in subsets[:40]:
        for s in range(seeds):
            solver = Solver(random.Random(s * 7919 + hash(tuple(words)) & 0xffff), node_budget)
            try:
                res = solver.solve(spangram, words)
            except TimeoutError:
                continue
            if res:
                grid = [[solver.grid[r][c] for c in range(W)] for r in range(H)]
                entries = [dict(word=spangram, cells=[list(p) for p in res[spangram]], spangram=True)]
                for w in words:
                    entries.append(dict(word=w, cells=[list(p) for p in res[w]], spangram=False))
                return dict(theme=pack['theme'], why=pack['why'], width=W, height=H,
                            grid=grid, spangram=spangram, entries=entries,
                            words=words)
    return None


def verify(pz):
    """Assert perfect tiling: every cell used exactly once, adjacency valid,
    letters match grid, spangram spans."""
    used = {}
    for e in pz['entries']:
        cells = [tuple(c) for c in e['cells']]
        assert len(cells) == len(e['word']), f"len mismatch {e['word']}"
        for i, (r, c) in enumerate(cells):
            assert pz['grid'][r][c] == e['word'][i], f"letter mismatch {e['word']}"
            assert (r, c) not in used, f"overlap at {(r, c)} between {used.get((r, c))} and {e['word']}"
            used[(r, c)] = e['word']
            if i:
                pr, pc = cells[i - 1]
                assert max(abs(pr - r), abs(pc - c)) == 1, f"non-adjacent step in {e['word']}"
    assert len(used) == N, f"board not fully covered: {len(used)}/{N}"
    # No crossings: no diagonal segment may cross another on the opposite
    # diagonal of the same 2x2 block.
    segs = set()
    diags = []
    for e in pz['entries']:
        cells = [tuple(c) for c in e['cells']]
        for i in range(1, len(cells)):
            a, b = cells[i - 1], cells[i]
            segs.add(frozenset({a, b}))
            if a[0] != b[0] and a[1] != b[1]:
                diags.append((a, b))
    for (r, c), (nr, nc) in diags:
        assert frozenset({(r, nc), (nr, c)}) not in segs, f"crossing near {(r, c)}-{(nr, nc)}"
    sp = next(e for e in pz['entries'] if e['spangram'])
    rows = {r for r, _ in (tuple(c) for c in sp['cells'])}
    cols = {c for _, c in (tuple(c) for c in sp['cells'])}
    assert (0 in rows and H - 1 in rows) or (0 in cols and W - 1 in cols), "spangram does not span"


def emit(puzzles, path):
    lines = ['"""Frozen Strands puzzles — perfect-tiling layouts (see scripts/build_strands.py).',
             '',
             'DO NOT hand-edit paths: every board is a verified perfect tiling of the 6x5',
             'grid (all 30 cells used once, 8-directional snakes that never cross, spanning',
             'spangram). The runtime serves these directly and re-verifies on load.',
             '"""',
             '',
             'STRANDS_PUZZLES = [']
    for pz in puzzles:
        lines.append('    {')
        lines.append(f'        "theme": {pz["theme"]!r},')
        lines.append(f'        "why": {pz["why"]!r},')
        lines.append(f'        "width": {pz["width"]}, "height": {pz["height"]},')
        lines.append(f'        "spangram": {pz["spangram"]!r},')
        grid_rows = ', '.join(repr(''.join(row)) for row in pz['grid'])
        lines.append(f'        "grid": [{grid_rows}],')
        lines.append('        "entries": [')
        for e in pz['entries']:
            cells = ', '.join(f'({r},{c})' for r, c in e['cells'])
            lines.append(f'            {{"word": {e["word"]!r}, "spangram": {e["spangram"]}, "cells": [{cells}]}},')
        lines.append('        ],')
        lines.append('    },')
    lines.append(']')
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else 'app/services/strands_puzzles.py'
    puzzles = []
    for pack in PACKS:
        t0 = time.time()
        print(f"Building '{pack['theme']}' (spangram {clean(pack['spangram'])})...")
        pz = build_pack(pack)
        if pz:
            verify(pz)
            puzzles.append(pz)
            words = ' '.join(pz['words'])
            print(f"  ok in {time.time()-t0:.1f}s  words: {words}")
        else:
            print(f"  FAILED in {time.time()-t0:.1f}s")
    emit(puzzles, out)
    print(f"\nWrote {len(puzzles)}/{len(PACKS)} puzzles to {out}")


if __name__ == '__main__':
    main()
