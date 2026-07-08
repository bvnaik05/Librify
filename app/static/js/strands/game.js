// Orchestrator. Owns game state and the intro → board → complete flow, wiring
// the board, gestures, hints, sound, animations and UI helpers together. This
// is the only module the page loads directly.

import { api } from './api.js';
import { sound } from './sound.js';
import * as anim from './animations.js';
import { BONUS_WORDS } from './dictionary.js';
import { Selection, matchEntry } from './selection.js';
import { Board } from './board.js';
import { Gestures } from './gestures.js';
import { Hints } from './hints.js';
import * as ui from './ui.js';

export class StrandsGame {
  constructor(root, { onClose } = {}) {
    this.root = root;
    this.onClose = onClose || (() => {});
    this._lastLen = 0;
    this._submitted = false;
    this._meId = window._memberId || null;   // for leaderboard highlighting
  }

  async start() {
    this.root.classList.add('strands-root');
    this.root.innerHTML = '<div class="strands-app"><div class="sx-loading">Turning the page…</div></div>';
    this._escHandler = (e) => { if (e.key === 'Escape') this.close(); };
    document.addEventListener('keydown', this._escHandler);
    try {
      this.data = await api.puzzle();
    } catch (e) {
      this.root.innerHTML = `<div class="strands-app"><div class="sx-loading">Couldn’t load today’s puzzle.<br><small>${ui.esc(e.message)}</small></div></div>`;
      return;
    }
    if (!this.data || !this.data.entries) {
      this.root.innerHTML = '<div class="strands-app"><div class="sx-loading">No puzzle available today.</div></div>';
      return;
    }
    this.entries = this.data.entries;
    this.total = this.entries.length;
    this.found = new Set();
    this.hints = new Hints();
    this.hintsUsed = 0;
    this._hintWord = null;    // theme word currently revealed by a hint
    this._hintStage = 0;      // 0 none, 1 letters shown, 2 placement shown
    this._events = [];        // chronological solve log for the recap grid
    this._intro();
  }

  // ── Screens ──────────────────────────────────────────────────────────
  _closeBtn() { return '<button class="sx-close" id="sx-close" aria-label="Close game">✕</button>'; }
  _wireClose() { const b = this.root.querySelector('#sx-close'); if (b) b.onclick = () => this.close(); }

  _intro() {
    this.root.innerHTML = `
      <div class="strands-app sx-intro-screen">
        ${this._closeBtn()}
        <div class="sx-intro">
          <div class="sx-intro-eyebrow">Today’s Theme</div>
          <h2 class="sx-intro-theme">“${ui.esc(this.data.theme)}”</h2>
          <p class="sx-intro-hint">${this.total} hidden words to find — one spans the whole board.</p>
          ${this.data.already_played ? '<p class="sx-intro-note">You’ve already earned today’s coin — play again just for the joy of it.</p>' : ''}
          <button class="sx-btn primary lg" id="sx-begin">Begin</button>
          <div class="sx-intro-stats">${ui.statTiles(this.data.stats || {})}</div>
        </div>
      </div>`;
    this._wireClose();
    this.root.querySelector('#sx-begin').onclick = () => { sound._resume(); this._play(); };
  }

  _play() {
    this.root.innerHTML = `
      <div class="strands-app">
        ${this._closeBtn()}
        <header class="sx-header">
          <div class="sx-eyebrow">Today’s Theme</div>
          <div class="sx-theme">“${ui.esc(this.data.theme)}”</div>
          <div class="sx-progressbar"><i id="sx-progress"></i></div>
          <div class="sx-meta"><span id="sx-progress-label"></span><span class="sx-dot">·</span><span id="sx-timer">0:00</span></div>
        </header>
        <main class="sx-main">
          <div class="sx-board-wrap"><div id="sx-board"></div><div class="sx-current" id="sx-current" aria-live="polite"></div></div>
          <aside class="sx-side">
            <div class="sx-panel-head">Theme words</div>
            <div class="sx-panel" id="sx-panel"></div>
            <div class="sx-controls">
              <button class="sx-btn" id="sx-hint"><span>💡</span><span id="sx-hint-label">Hint</span></button>
              <button class="sx-btn ghost" id="sx-clear">Clear</button>
            </div>
            <div class="sx-hint-note" id="sx-hint-note"></div>
          </aside>
        </main>
        <div class="sx-banner" id="sx-banner" aria-live="polite"></div>
      </div>`;
    this._wireClose();

    this.sel = new Selection();
    this.board = new Board(this.root.querySelector('#sx-board'), this.data, {
      onVisitKey: (r, c) => this.gestures && this.gestures.tap(r, c),
    });
    this.gestures = new Gestures(this.board, this.sel, {
      onChange: (p, pt) => this._onChange(p, pt),
      onCommit: (p) => this._onCommit(p),
    });
    ui.renderPanel(this.root.querySelector('#sx-panel'), this.entries);
    this._refreshProgress();
    this._updateHintBtn();
    this.board.loadIn();

    this.startTime = Date.now();
    this._elapsed = 0;
    this._timer = setInterval(() => {
      this._elapsed = Math.floor((Date.now() - this.startTime) / 1000);
      const t = this.root.querySelector('#sx-timer');
      if (t) t.textContent = ui.fmtTime(this._elapsed);
    }, 1000);

    this.root.querySelector('#sx-hint').onclick = () => this._useHint();
    this.root.querySelector('#sx-clear').onclick = () => { this.gestures.cancel(); this._lastLen = 0; };
  }

  // ── Selection callbacks ──────────────────────────────────────────────
  _onChange(path, pointer) {
    this.board.renderSelection(path, pointer);
    const cur = this.root.querySelector('#sx-current');
    if (cur) cur.textContent = path.map(p => this.data.grid[p.r][p.c]).join('');
    if (path.length > this._lastLen) { sound.select(path.length); anim.vibrate(5); }
    this._lastLen = path.length;
  }

  _onCommit(path) {
    const word = path.map(p => this.data.grid[p.r][p.c]).join('');
    const entry = matchEntry(word, this.entries);
    const tip = path[path.length - 1];

    if (entry && !this.found.has(entry.word)) {
      this._foundWord(entry, tip);
    } else if (entry) {
      this._flash('Already found', false);           // known word, no penalty
    } else if (word.length >= 4 && BONUS_WORDS.has(word) && !this._isTheme(word)) {
      const earned = this.hints.registerBonus(word);
      sound.hint();
      this._updateHintBtn();
      this._flash(earned ? '💡 Hint earned!' : `Nice word! ${this.hints.toNext} more non-theme word${this.hints.toNext > 1 ? 's' : ''} for a hint`, false);
    } else {
      anim.shake(this.board.el);
      sound.invalid();
      anim.vibrate(18);
    }
    this.sel.reset();
    this._lastLen = 0;
    this._onChange([], null);
  }

  _isTheme(word) { return this.entries.some(e => e.word === word); }

  _foundWord(entry, tip) {
    this.found.add(entry.word);
    this._events.push({ type: entry.spangram ? 'spangram' : 'theme' });
    this.board.commitFound(entry);
    if (entry.word === this._hintWord) {   // solved the hinted word — clear it
      this.board.clearHint();
      this._hintWord = null;
      this._hintStage = 0;
      this._updateHintBtn();
    }
    const panel = this.root.querySelector('#sx-panel');
    ui.markPanelFound(panel, entry);
    this._refreshProgress();

    const tipEl = tip ? this.board.tiles[tip.r][tip.c] : null;
    const row = panel.querySelector(`.sx-word[data-word="${CSS.escape(entry.word)}"]`);
    anim.flyTo(tipEl, row, entry.word, entry.spangram ? '#e6b422' : '#4a90c2');

    if (entry.spangram) {
      sound.spangram();
      anim.vibrate(30);
      anim.confetti(this.root.querySelector('.strands-app'), { palette: ['#b0873f', '#a63d40', '#2f5d4a', '#e8dcc2'] });
      this._flash(`✦ Spangram!  ${this.data.why}`, true, 3600);
    } else {
      sound.correct();
      anim.vibrate(14);
    }

    if (this.found.size === this.total) this._complete();
  }

  _refreshProgress() {
    ui.updateProgress(
      this.root.querySelector('#sx-progress'),
      this.root.querySelector('#sx-progress-label'),
      this.found.size, this.total);
  }

  // ── Hints (two-stage, like NYT Strands) ──────────────────────────────
  // First hint on a word dash-highlights its letters (order hidden); a second
  // hint on that same word reveals its exact placement. Hints are banked by
  // tracing non-theme words.
  _useHint() {
    const unfound = this.entries.filter(e => !this.found.has(e.word));
    if (!unfound.length) return;
    if (!this.hints.consume()) {
      this._flash(`Find ${this.hints.toNext} more non-theme word${this.hints.toNext > 1 ? 's' : ''} to earn a hint`, false);
      return;
    }
    this.hintsUsed += 1;
    this._events.push({ type: 'hint' });

    if (this._hintWord && this._hintStage === 1 && !this.found.has(this._hintWord)) {
      // Escalate the already-highlighted word to a full placement reveal.
      const entry = this.entries.find(e => e.word === this._hintWord);
      this.board.showHintPath(entry);
      this._hintStage = 2;
      this._flash('Hint — here’s exactly where it goes', false);
    } else {
      // Highlight the letters of a fresh word (shortest non-spangram first).
      const pool = unfound.filter(e => !e.spangram);
      const pick = (pool.length ? pool : unfound)
        .slice().sort((a, b) => a.word.length - b.word.length)[0];
      this._hintWord = pick.word;
      this._hintStage = 1;
      this.board.showHintCells(pick.cells);
      this._flash('Hint — these letters spell a theme word', false);
    }
    sound.hint();
    this._updateHintBtn();
  }

  _updateHintBtn() {
    const label = this.root.querySelector('#sx-hint-label');
    const btn = this.root.querySelector('#sx-hint');
    const note = this.root.querySelector('#sx-hint-note');
    if (!label) return;
    label.textContent = this.hints.available > 0 ? `Hint · ${this.hints.available}` : 'Hint';
    btn.classList.toggle('is-ready', this.hints.available > 0);
    const canEscalate = this._hintStage === 1 && this._hintWord && !this.found.has(this._hintWord);
    note.textContent = this.hints.available > 0
      ? (canEscalate
          ? 'Hint ready — reveal exactly where the highlighted word goes'
          : `${this.hints.available} hint${this.hints.available > 1 ? 's' : ''} ready to reveal a theme word`)
      : `Trace non-theme words to earn hints — ${this.hints.toNext} to go`;
  }

  _flash(text, big, ms = 1800) {
    const b = this.root.querySelector('#sx-banner');
    if (!b) return;
    b.textContent = text;
    b.className = 'sx-banner show' + (big ? ' big' : '');
    clearTimeout(this._flashT);
    this._flashT = setTimeout(() => { b.className = 'sx-banner'; }, ms);
  }

  // ── Completion ───────────────────────────────────────────────────────
  async _complete() {
    clearInterval(this._timer);
    if (this.gestures) this.gestures.enabled = false;
    sound.complete();
    anim.confetti(this.root.querySelector('.strands-app'), { count: 44 });

    const res = await this._submit(true);
    setTimeout(() => this._renderComplete(res), 950);
  }

  async _submit(completed) {
    if (this._submitted) return this._lastRes;
    this._submitted = true;
    let res;
    try {
      res = await api.submit({
        found: [...this.found], time_seconds: this._elapsed || 0, hints_used: this.hintsUsed,
      });
    } catch (e) {
      res = {
        completed, words_found: this.found.size, total_words: this.total,
        completion_pct: Math.round(this.found.size / this.total * 100),
        daily_rank: null, stats: this.data.stats || {}, balance: '—', coin_awarded: 0,
      };
    }
    this._lastRes = res;
    return res;
  }

  _renderComplete(res) {
    this.root.innerHTML = `<div class="strands-app">${this._closeBtn()}${ui.completionHTML(res, this._elapsed, this.hintsUsed, this._events)}</div>`;
    this._wireClose();
    const done = this.root.querySelector('#sx-comp-done');
    if (done) done.onclick = () => this.close();
    const lbBtn = this.root.querySelector('#sx-comp-leaderboard');
    const lbBox = this.root.querySelector('#sx-comp-lb');
    if (lbBtn) lbBtn.onclick = async () => {
      lbBox.hidden = false;
      lbBox.innerHTML = '<div class="sx-lb-empty">Loading…</div>';
      try {
        const data = await api.leaderboard();
        ui.renderLeaderboard(lbBox, data, this._meId, 'fastest');
      } catch (e) { lbBox.innerHTML = `<div class="sx-lb-empty">${ui.esc(e.message)}</div>`; }
      lbBtn.disabled = true;
    };
  }

  // ── Teardown ─────────────────────────────────────────────────────────
  async close() {
    // Record an honest partial attempt if they made progress but didn't finish.
    if (!this._submitted && this.found && this.found.size > 0) {
      this._submit(false);
    }
    clearInterval(this._timer);
    if (this.gestures) this.gestures.destroy();
    if (this.board) this.board.destroy();
    document.removeEventListener('keydown', this._escHandler);
    this.root.classList.remove('strands-root');
    this.root.innerHTML = '';
    this.onClose();
  }
}

// Convenience launcher used by the page.
export function launchStrands(root, opts) {
  const game = new StrandsGame(root, opts);
  game.start();
  return game;
}
