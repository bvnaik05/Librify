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
export function renderPanel(container, entries) {
  container.innerHTML = entries.map(e => {
    const boxes = Array.from(e.word).map(() => '<i class="sx-box"></i>').join('');
    return `<div class="sx-word${e.spangram ? ' is-spangram' : ''}" data-word="${esc(e.word)}" aria-label="Hidden word, ${e.word.length} letters">
      <span class="sx-word-slots">${boxes}</span>
    </div>`;
  }).join('');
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

// ── Completion screen ──────────────────────────────────────────────────
export function completionHTML(res, elapsed, hintsUsed) {
  const pct = res.completion_pct != null ? res.completion_pct : 0;
  const stats = res.stats || {};
  const rankLine = res.daily_rank
    ? `You're <b>#${res.daily_rank}</b> among today's solvers`
    : 'Puzzle recorded';
  const streak = stats.current_streak || 0;
  const C = 2 * Math.PI * 52;
  const title = res.completed ? 'Puzzle Complete' : 'Nice try';
  const emoji = res.completed ? '📖' : '🔖';
  return `
    <div class="sx-complete">
      <div class="sx-comp-ring">
        <svg viewBox="0 0 120 120">
          <circle class="rt" cx="60" cy="60" r="52"></circle>
          <circle class="rb" id="sx-comp-ring" cx="60" cy="60" r="52"
                  stroke-dasharray="${C}" stroke-dashoffset="${C}"></circle>
        </svg>
        <div class="sx-comp-ring-c"><div class="sx-comp-pct">${pct}%</div><div class="sx-comp-sub">complete</div></div>
      </div>
      <div class="sx-comp-title">${emoji} ${title}</div>
      <div class="sx-comp-rank">${rankLine}</div>
      <div class="sx-comp-grid">
        <div class="sx-stat"><div class="sx-stat-v">${fmtTime(elapsed)}</div><div class="sx-stat-l">Time</div></div>
        <div class="sx-stat"><div class="sx-stat-v">${hintsUsed}</div><div class="sx-stat-l">Hints used</div></div>
        <div class="sx-stat"><div class="sx-stat-v">${res.words_found}/${res.total_words}</div><div class="sx-stat-l">Words found</div></div>
        <div class="sx-stat"><div class="sx-stat-v">${streak}🔥</div><div class="sx-stat-l">Reading streak</div></div>
      </div>
      <div class="sx-comp-tomorrow">A fresh reading theme arrives tomorrow. See you then.</div>
      <div class="sx-comp-actions">
        <button class="sx-btn ghost" id="sx-comp-leaderboard">Leaderboard</button>
        <button class="sx-btn primary" id="sx-comp-done">Done</button>
      </div>
      <div class="sx-comp-lb" id="sx-comp-lb" hidden></div>
    </div>`;
}
