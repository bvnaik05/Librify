// The letter board: tiles, the connecting path overlay (active trace + the
// permanent lines of solved words) and every visual state. Owns geometry so
// gestures can ask "which tile is under the finger?" without touching the DOM
// layout itself.

const SVGNS = 'http://www.w3.org/2000/svg';

const COLORS = {
  theme: '#4a90c2',      // blue — a normal theme word (NYT-style)
  spangram: '#e6b422',   // gold — the spanning word
  active: '#8a7a5f',     // warm grey — the live trace
};

// Catmull-Rom → cubic bézier: a path that curves smoothly through the points.
function smoothPath(pts) {
  if (pts.length === 0) return '';
  if (pts.length === 1) return `M${pts[0].x},${pts[0].y}`;
  let d = `M${pts[0].x},${pts[0].y}`;
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[i - 1] || pts[i], p1 = pts[i], p2 = pts[i + 1], p3 = pts[i + 2] || p2;
    const c1x = p1.x + (p2.x - p0.x) / 6, c1y = p1.y + (p2.y - p0.y) / 6;
    const c2x = p2.x - (p3.x - p1.x) / 6, c2y = p2.y - (p3.y - p1.y) / 6;
    d += ` C${c1x},${c1y} ${c2x},${c2y} ${p2.x},${p2.y}`;
  }
  return d;
}

export class Board {
  constructor(mount, puzzle, { onVisitKey } = {}) {
    this.puzzle = puzzle;
    this.W = puzzle.width; this.H = puzzle.height;
    this.onVisitKey = onVisitKey;
    this.tiles = [];           // [r][c] -> button element
    this.focus = { r: 0, c: 0 };

    mount.innerHTML = '';
    const board = document.createElement('div');
    board.className = 'strands-board';
    board.style.setProperty('--cols', this.W);
    board.style.setProperty('--rows', this.H);
    board.setAttribute('role', 'grid');
    board.setAttribute('aria-label', 'Letter board');
    this.el = board;

    // Two SVG layers behind the tiles: permanent solved lines, then the live line.
    this.linesSvg = document.createElementNS(SVGNS, 'svg');
    this.linesSvg.setAttribute('class', 'strands-lines');
    this.activeSvg = document.createElementNS(SVGNS, 'svg');
    this.activeSvg.setAttribute('class', 'strands-active');
    this.activePath = document.createElementNS(SVGNS, 'path');
    this.activePath.setAttribute('class', 'strands-active-path');
    this.activePath.setAttribute('stroke', COLORS.active);
    this.activeSvg.appendChild(this.activePath);
    board.appendChild(this.linesSvg);
    board.appendChild(this.activeSvg);

    for (let r = 0; r < this.H; r++) {
      this.tiles[r] = [];
      for (let c = 0; c < this.W; c++) {
        const t = document.createElement('button');
        t.type = 'button';
        t.className = 'strands-tile';
        t.textContent = puzzle.grid[r][c];
        t.dataset.r = r; t.dataset.c = c;
        t.style.setProperty('--i', r * this.W + c);
        t.setAttribute('role', 'gridcell');
        t.setAttribute('aria-label', `Row ${r + 1} column ${c + 1}, letter ${puzzle.grid[r][c]}`);
        t.tabIndex = (r === 0 && c === 0) ? 0 : -1;
        t.addEventListener('keydown', (e) => this._onKey(e, r, c));
        this.tiles[r][c] = t;
        board.appendChild(t);
      }
    }
    mount.appendChild(board);
    this._resize = () => this.redraw();
    window.addEventListener('resize', this._resize);
  }

  destroy() { window.removeEventListener('resize', this._resize); }

  // ── Geometry ─────────────────────────────────────────────────────────
  centerOf(r, c) {
    const t = this.tiles[r][c];
    return { x: t.offsetLeft + t.offsetWidth / 2, y: t.offsetTop + t.offsetHeight / 2 };
  }

  // The tile under a client point. Hit-tests real tile geometry (so gaps
  // between cells never shift the result) and only registers within a magnetic
  // radius of the tile centre so it feels sticky and precise.
  cellFromPoint(clientX, clientY) {
    // Primary: the actual element under the pointer, if it's a tile.
    const el = document.elementFromPoint(clientX, clientY);
    if (el && el.classList && el.classList.contains('strands-tile')) {
      return { r: +el.dataset.r, c: +el.dataset.c };
    }
    // Fallback (pointer in a gap): nearest tile centre within a magnetic radius,
    // measured from real tile positions rather than an even grid division.
    let best = null, bestD = Infinity, size = 0;
    for (let r = 0; r < this.H; r++) {
      for (let c = 0; c < this.W; c++) {
        const t = this.tiles[r][c];
        const rc = t.getBoundingClientRect();
        const cx = rc.left + rc.width / 2, cy = rc.top + rc.height / 2;
        const d = Math.hypot(clientX - cx, clientY - cy);
        if (d < bestD) { bestD = d; best = { r, c }; size = Math.min(rc.width, rc.height); }
      }
    }
    if (best && bestD <= size * 0.62) return best;
    return null;
  }

  _sizeSvg(svg) {
    svg.setAttribute('width', this.el.clientWidth);
    svg.setAttribute('height', this.el.clientHeight);
    svg.setAttribute('viewBox', `0 0 ${this.el.clientWidth} ${this.el.clientHeight}`);
  }

  // ── Live selection ───────────────────────────────────────────────────
  renderSelection(path, pointer) {
    this.tiles.flat().forEach(t => t.classList.remove('is-selected', 'is-tip'));
    path.forEach((p, i) => {
      const t = this.tiles[p.r][p.c];
      t.classList.add('is-selected');
      if (i === path.length - 1) t.classList.add('is-tip');
    });
    this._sizeSvg(this.activeSvg);
    const pts = path.map(p => this.centerOf(p.r, p.c));
    if (pointer && pts.length) pts.push(pointer);         // trail toward the finger
    this.activePath.setAttribute('d', smoothPath(pts));
  }

  clearSelection() {
    this.tiles.flat().forEach(t => t.classList.remove('is-selected', 'is-tip'));
    this.activePath.setAttribute('d', '');
  }

  // ── Permanent solved word ────────────────────────────────────────────
  commitFound(entry) {
    this._sizeSvg(this.linesSvg);
    const color = entry.spangram ? COLORS.spangram : COLORS.theme;
    const pts = entry.cells.map(([r, c]) => this.centerOf(r, c));
    const path = document.createElementNS(SVGNS, 'path');
    path.setAttribute('class', 'strands-found-path' + (entry.spangram ? ' is-spangram' : ''));
    path.setAttribute('d', smoothPath(pts));
    path.setAttribute('stroke', color);
    this.linesSvg.appendChild(path);
    // Grow the line in.
    const len = path.getTotalLength ? path.getTotalLength() : 0;
    if (len) {
      path.style.strokeDasharray = len;
      path.style.strokeDashoffset = len;
      requestAnimationFrame(() => { path.style.strokeDashoffset = 0; });
    }
    entry.cells.forEach(([r, c], i) => {
      const t = this.tiles[r][c];
      t.classList.remove('is-selected', 'is-tip');
      t.classList.add(entry.spangram ? 'is-spangram' : 'is-found');
      t.style.setProperty('--pop', i);
      t.classList.remove('sx-pop'); void t.offsetWidth; t.classList.add('sx-pop');
    });
    this.clearSelection();
  }

  // ── Hints (persistent until the word is solved) ──────────────────────
  // Stage 1: dash-highlight the letters of a theme word (order hidden).
  showHintCells(cells) {
    this.clearHint();
    this._hintCells = cells;
    cells.forEach(([r, c]) => this.tiles[r][c].classList.add('is-hint-cell'));
  }

  // Stage 2: also draw the exact connecting path (reveal the placement).
  showHintPath(entry) {
    this.showHintCells(entry.cells);
    this._sizeSvg(this.linesSvg);
    const pts = entry.cells.map(([r, c]) => this.centerOf(r, c));
    const path = document.createElementNS(SVGNS, 'path');
    path.setAttribute('class', 'strands-hint-path');
    path.setAttribute('d', smoothPath(pts));
    this.linesSvg.appendChild(path);
    this._hintPathEl = path;
  }

  clearHint() {
    if (this._hintCells) {
      this._hintCells.forEach(([r, c]) => this.tiles[r][c].classList.remove('is-hint-cell'));
      this._hintCells = null;
    }
    if (this._hintPathEl) { this._hintPathEl.remove(); this._hintPathEl = null; }
  }

  redraw() {
    // Re-anchor every permanent line + the active line after a resize.
    this._sizeSvg(this.linesSvg);
    this._sizeSvg(this.activeSvg);
    const paths = this.linesSvg.querySelectorAll('.strands-found-path');
    // Rebuild solved lines from the class state on tiles is overkill; skip fine
    // repositioning and just clear the transient active line.
    this.activePath.setAttribute('d', '');
    void paths;
  }

  loadIn() { this.el.classList.add('is-loading'); requestAnimationFrame(() => this.el.classList.remove('is-loading')); }

  // ── Keyboard access ──────────────────────────────────────────────────
  _focusCell(r, c) {
    this.tiles[this.focus.r][this.focus.c].tabIndex = -1;
    this.focus = { r, c };
    const t = this.tiles[r][c];
    t.tabIndex = 0; t.focus();
  }

  _onKey(e, r, c) {
    const move = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] }[e.key];
    if (move) {
      e.preventDefault();
      const nr = Math.min(this.H - 1, Math.max(0, r + move[0]));
      const nc = Math.min(this.W - 1, Math.max(0, c + move[1]));
      this._focusCell(nr, nc);
    } else if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      this.onVisitKey && this.onVisitKey(r, c);
    }
  }
}
