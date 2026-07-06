// Pointer + touch gesture handling. Turns raw pointer events on the board into
// selection changes, supporting both a continuous drag and a tap-by-tap build
// (tap letters, tap the tip again to submit). Uses Pointer Events so mouse,
// touch and pen all share one path, and rAF-throttles the "line follows the
// finger" updates so dragging stays at 60fps.

export class Gestures {
  constructor(board, selection, { onChange, onCommit }) {
    this.board = board;
    this.sel = selection;
    this.onChange = onChange;
    this.onCommit = onCommit;
    this.enabled = true;

    this.down = false;
    this.moved = false;
    this.tapMode = false;
    this.commitOnUp = false;
    this._pointer = null;
    this._raf = 0;

    const el = board.el;
    this._onDown = this._down.bind(this);
    this._onMove = this._move.bind(this);
    this._onUp = this._up.bind(this);
    el.addEventListener('pointerdown', this._onDown);
    window.addEventListener('pointermove', this._onMove, { passive: false });
    window.addEventListener('pointerup', this._onUp);
    window.addEventListener('pointercancel', this._onUp);
  }

  destroy() {
    this.board.el.removeEventListener('pointerdown', this._onDown);
    window.removeEventListener('pointermove', this._onMove);
    window.removeEventListener('pointerup', this._onUp);
    window.removeEventListener('pointercancel', this._onUp);
  }

  _boardPoint(e) {
    const rect = this.board.el.getBoundingClientRect();
    return { x: e.clientX - rect.left, y: e.clientY - rect.top };
  }

  _emit() {
    if (this._raf) return;
    this._raf = requestAnimationFrame(() => {
      this._raf = 0;
      this.onChange(this.sel.path, this._pointer);
    });
  }

  _down(e) {
    if (!this.enabled) return;
    const cell = this.board.cellFromPoint(e.clientX, e.clientY);
    if (!cell) return;
    e.preventDefault();
    this.board.el.setPointerCapture && this.board.el.setPointerCapture(e.pointerId);
    this.down = true;
    this.moved = false;
    this._pointer = this._boardPoint(e);

    if (this.tapMode && this.sel.length) {
      const tip = this.sel.last;
      if (tip.r === cell.r && tip.c === cell.c) {
        this.commitOnUp = true;                 // tapping the tip submits
        return;
      }
      const res = this.sel.visit(cell.r, cell.c);
      if (res === 'noop') {                      // tapped a far tile → new word
        if (this.sel.length >= 2) this.onCommit(this.sel.path);
        this.sel.reset();
        this.sel.visit(cell.r, cell.c);
      }
    } else {
      this.sel.reset();
      this.sel.visit(cell.r, cell.c);
      this.tapMode = false;
    }
    this._emit();
  }

  _move(e) {
    if (!this.down || !this.enabled) return;
    e.preventDefault();
    this._pointer = this._boardPoint(e);
    const cell = this.board.cellFromPoint(e.clientX, e.clientY);
    if (cell) {
      const tip = this.sel.last;
      if (!tip || tip.r !== cell.r || tip.c !== cell.c) {
        const res = this.sel.visit(cell.r, cell.c);
        if (res === 'added' || res === 'undo') this.moved = true;
      }
    }
    this._emit();
  }

  _up() {
    if (!this.down) return;
    this.down = false;
    this._pointer = null;

    if (this.moved && this.sel.length >= 2) {
      this.tapMode = false; this.commitOnUp = false;
      this.onCommit(this.sel.path);
      return;
    }
    if (this.commitOnUp) {
      this.commitOnUp = false; this.tapMode = false;
      if (this.sel.length >= 2) this.onCommit(this.sel.path);
      else { this.sel.reset(); this.onChange(this.sel.path, null); }
      return;
    }
    // A plain tap that added a letter → enter tap-build mode.
    if (this.sel.length >= 1) { this.tapMode = true; this.onChange(this.sel.path, null); }
  }

  // Keyboard/programmatic equivalent of a tap on a tile (arrow-key + Enter).
  tap(r, c) {
    if (!this.enabled) return;
    if (this.tapMode && this.sel.length) {
      const tip = this.sel.last;
      if (tip.r === r && tip.c === c) {
        this.tapMode = false;
        if (this.sel.length >= 2) this.onCommit(this.sel.path); else this.sel.reset();
        this.onChange(this.sel.path, null);
        return;
      }
      const res = this.sel.visit(r, c);
      if (res === 'noop') {
        if (this.sel.length >= 2) this.onCommit(this.sel.path);
        this.sel.reset();
        this.sel.visit(r, c);
      }
    } else {
      this.sel.reset();
      this.sel.visit(r, c);
      this.tapMode = true;
    }
    this.onChange(this.sel.path, null);
  }

  cancel() {
    this.sel.reset();
    this.tapMode = false; this.commitOnUp = false; this.down = false;
    this.onChange(this.sel.path, null);
  }
}
