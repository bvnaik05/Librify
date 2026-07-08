// Presentational helpers — build and update the theme-words panel, progress,
// statistics and leaderboard, and the completion screen. Pure DOM string
// building; the orchestrator owns state and calls these.

export const esc = (s) => String(s == null ? '' : s)
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

export function fmtTime(sec) {
  if (sec == null) return '—';
  const m = Math.floor(sec / 60), s = sec % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

// ── Theme-words panel ──────────────────────────────────────────────────
// Rows are uniform placeholders — the word's length is never revealed (like NYT
// Strands). A row fills in with the word only once it's found.
export function renderPanel(container, entries) {
  container.innerHTML = entries.map(e =>
    `<div class="sx-word${e.spangram ? ' is-spangram' : ''}" data-word="${esc(e.word)}" aria-label="Hidden theme word">
      <span class="sx-pending"></span>
    </div>`).join('');
}

export function markPanelFound(container, entry) {
  const row = container.querySelector(`.sx-word[data-word="${CSS.escape(entry.word)}"]`);
  if (!row) return;
  row.classList.add('is-found');
  row.setAttribute('aria-label', `${entry.spangram ? 'Spangram' : 'Found word'}: ${entry.word}`);
  row.innerHTML = `<span class="sx-tick">✓</span><span class="sx-word-text">${esc(entry.word)}</span>` +
    (entry.spangram ? '<span class="sx-span-tag">spangram</span>' : '');
}

export function updateProgress(barEl, labelEl, found, total) {
  if (barEl) barEl.style.width = (total ? found / total * 100 : 0) + '%';
  if (labelEl) labelEl.textContent = `${found} of ${total} found`;
}

// ── Statistics ─────────────────────────────────────────────────────────
export function statTiles(stats) {
  const tiles = [
    ['Played', stats.games_played],
    ['Completed', stats.games_completed],
    ['Win rate', (stats.completion_rate || 0) + '%'],
    ['Current streak', stats.current_streak + '🔥'],
    ['Best streak', stats.longest_streak],
    ['Best time', fmtTime(stats.best_time)],
    ['Avg time', fmtTime(stats.avg_solve_time)],
    ['Avg hints', stats.avg_hints],
  ];
  return tiles.map(([l, v]) => `<div class="sx-stat"><div class="sx-stat-v">${esc(v)}</div><div class="sx-stat-l">${esc(l)}</div></div>`).join('');
}

// ── Leaderboard ────────────────────────────────────────────────────────
function avatar(url) {
  return url ? `<img class="sx-lb-av" src="${esc(url)}" referrerpolicy="no-referrer" alt="">`
    : '<span class="sx-lb-av"></span>';
}
function rankBadge(r) { return r <= 3 ? ['🥇', '🥈', '🥉'][r - 1] : r; }

export function renderLeaderboard(container, data, meId, tab = 'fastest') {
  const rows = {
    fastest: (data.fastest || []).map(r =>
      lbRow(r, meId, `${fmtTime(r.time_seconds)}${r.hints_used ? ` · ${r.hints_used} hint${r.hints_used > 1 ? 's' : ''}` : ''}`)),
    streaks: (data.streaks || []).map(r => lbRow(r, meId, `${r.streak}🔥`)),
    solved: (data.most_solved || []).map(r => lbRow(r, meId, `${r.solved} solved`)),
  };
  const empty = '<div class="sx-lb-empty">No entries yet — be the first today!</div>';
  container.innerHTML = `
    <div class="sx-lb-tabs">
      ${['fastest', 'streaks', 'solved'].map(t =>
        `<button class="sx-lb-tab${t === tab ? ' is-active' : ''}" data-tab="${t}">${{ fastest: 'Fastest today', streaks: 'Streaks', solved: 'Most solved' }[t]}</button>`).join('')}
    </div>
    <div class="sx-lb-list">${rows[tab].join('') || empty}</div>`;
  container.querySelectorAll('.sx-lb-tab').forEach(b =>
    b.addEventListener('click', () => renderLeaderboard(container, data, meId, b.dataset.tab)));
}

function lbRow(r, meId, right) {
  return `<div class="sx-lb-row${r.member_id === meId ? ' is-me' : ''}">
    <span class="sx-lb-rank${r.rank <= 3 ? ' top' : ''}">${rankBadge(r.rank)}</span>
    ${avatar(r.avatar_url)}
    <span class="sx-lb-name">${esc(r.name)}</span>
    <span class="sx-lb-right">${esc(right)}</span>
  </div>`;
}

// ── Completion screen (NYT-style solve recap) ──────────────────────────
// The recap grid reconstructs the play chronologically: one disc per theme word
// (blue) or spangram (yellow), a 💡 wherever a hint was spent — in the order
// they happened, just like NYT Strands.
function solveCell(e) {
  if (e.type === 'hint') return '<span class="sx-dot-hint">💡</span>';
  return `<span class="sx-dot ${e.type === 'spangram' ? 'is-span' : 'is-theme'}"></span>`;
}

export function completionHTML(res, elapsed, hintsUsed, events = []) {
  const stats = res.stats || {};
  const streak = stats.current_streak || 0;
  const completed = !!res.completed;
  const title = completed ? 'Well Done!' : 'Nice try';
  const rankLine = res.daily_rank
    ? `You’re <b>#${res.daily_rank}</b> among today’s solvers`
    : (completed ? 'Every letter placed — the whole board solved.' : 'Progress saved for today.');
  const hintLine = hintsUsed ? ` You used <b>${hintsUsed}</b> hint${hintsUsed > 1 ? 's' : ''} 💡.` : '';
  const grid = events && events.length
    ? `<div class="sx-solvegrid">${events.map(solveCell).join('')}</div>` : '';

  return `
    <div class="sx-complete sx-complete-nyt">
      <div class="sx-comp-badge">★</div>
      <div class="sx-comp-title">${title}</div>
      <div class="sx-comp-rank">${rankLine}</div>
      ${grid}
      <div class="sx-comp-caption">Nice job finding the theme words 🔵 and Spangram 🟡.${hintLine}</div>
      <div class="sx-comp-grid sx-comp-grid-3">
        <div class="sx-stat"><div class="sx-stat-v">${fmtTime(elapsed)}</div><div class="sx-stat-l">Time</div></div>
        <div class="sx-stat"><div class="sx-stat-v">${res.words_found}/${res.total_words}</div><div class="sx-stat-l">Words</div></div>
        <div class="sx-stat"><div class="sx-stat-v">${streak}🔥</div><div class="sx-stat-l">Streak</div></div>
      </div>
      <div class="sx-comp-tomorrow">A fresh reading theme arrives tomorrow.</div>
      <div class="sx-comp-actions">
        <button class="sx-btn ghost" id="sx-comp-leaderboard">Leaderboard</button>
        <button class="sx-btn primary" id="sx-comp-done">Done</button>
      </div>
      <div class="sx-comp-lb" id="sx-comp-lb" hidden></div>
    </div>`;
}
