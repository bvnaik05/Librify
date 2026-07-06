// Pure selection + validation logic — no DOM. Owns the current traced path and
// decides what a completed trace matches. Kept framework-free and testable.

export function adjacent(a, b) {
  return Math.max(Math.abs(a.r - b.r), Math.abs(a.c - b.c)) === 1;
}

function sameCells(path, cells) {
  if (path.length !== cells.length) return false;
  return path.every((p, i) => p.r === cells[i][0] && p.c === cells[i][1]);
}

export class Selection {
  constructor() { this.path = []; }

  reset() { this.path = []; }
  get length() { return this.path.length; }
  get last() { return this.path[this.path.length - 1] || null; }
  indexOf(r, c) { return this.path.findIndex(p => p.r === r && p.c === c); }

  // Add / undo a tile the pointer moved onto. Returns:
  //   'added'   — new tile appended
  //   'undo'    — stepped back onto an earlier tile (path truncated)
  //   'noop'    — same tile, or a non-adjacent jump (ignored)
  visit(r, c) {
    const idx = this.indexOf(r, c);
    if (idx !== -1) {
      if (idx === this.path.length - 1) return 'noop';       // still on the tip
      this.path = this.path.slice(0, idx + 1);               // backtrack
      return 'undo';
    }
    const node = { r, c };
    if (this.path.length && !adjacent(this.last, node)) return 'noop';
    this.path.push(node);
    return 'added';
  }

  word(grid) { return this.path.map(p => grid[p.r][p.c]).join(''); }
}

// Does a completed path match a theme entry (in either direction)? Returns the
// entry, so exactly one placement counts — no accidental filler collisions.
export function matchEntry(path, entries) {
  for (const e of entries) {
    if (sameCells(path, e.cells) || sameCells([...path].reverse(), e.cells)) return e;
  }
  return null;
}
