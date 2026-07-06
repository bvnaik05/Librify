// Small animation utilities shared across the game. All are cheap, transform/
// opacity-only effects so they stay at 60fps, and each respects the user's
// reduce-motion preference.

const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

export function shake(el) {
  if (!el || reduce) return;
  el.classList.remove('sx-shake');
  void el.offsetWidth;
  el.classList.add('sx-shake');
  el.addEventListener('animationend', () => el.classList.remove('sx-shake'), { once: true });
}

export function vibrate(ms = 12) {
  if (reduce) return;
  if (navigator.vibrate) { try { navigator.vibrate(ms); } catch (_) {} }
}

// A short burst of paper-confetti from a point (or the element's centre).
export function confetti(host, { x, y, count = 26, palette } = {}) {
  if (reduce || !host) return;
  const rect = host.getBoundingClientRect();
  const cx = x != null ? x : rect.width / 2;
  const cy = y != null ? y : rect.height / 2;
  const colors = palette || ['#2f5d4a', '#a63d40', '#b08d4f', '#6b4f3a', '#e8dcc2'];
  const layer = document.createElement('div');
  layer.className = 'sx-confetti-layer';
  host.appendChild(layer);
  for (let i = 0; i < count; i++) {
    const p = document.createElement('i');
    const ang = Math.random() * Math.PI * 2;
    const dist = 60 + Math.random() * 140;
    p.style.setProperty('--tx', Math.cos(ang) * dist + 'px');
    p.style.setProperty('--ty', (Math.sin(ang) * dist - 40) + 'px');
    p.style.setProperty('--rot', (Math.random() * 720 - 360) + 'deg');
    p.style.left = cx + 'px'; p.style.top = cy + 'px';
    p.style.background = colors[i % colors.length];
    p.style.animationDelay = (Math.random() * 0.08) + 's';
    layer.appendChild(p);
  }
  setTimeout(() => layer.remove(), 1300);
}

// Fly a ghost of the found word from the board toward its slot in the panel.
export function flyTo(fromEl, toEl, text, color) {
  if (reduce || !fromEl || !toEl) { return Promise.resolve(); }
  const a = fromEl.getBoundingClientRect();
  const b = toEl.getBoundingClientRect();
  const ghost = document.createElement('div');
  ghost.className = 'sx-fly';
  ghost.textContent = text;
  ghost.style.left = (a.left + a.width / 2) + 'px';
  ghost.style.top = (a.top + a.height / 2) + 'px';
  if (color) ghost.style.color = color;
  document.body.appendChild(ghost);
  const dx = (b.left + b.width / 2) - (a.left + a.width / 2);
  const dy = (b.top + b.height / 2) - (a.top + a.height / 2);
  return ghost.animate([
    { transform: 'translate(-50%,-50%) scale(1)', opacity: 1 },
    { transform: `translate(calc(-50% + ${dx}px), calc(-50% + ${dy}px)) scale(0.6)`, opacity: 0 },
  ], { duration: 620, easing: 'cubic-bezier(0.16,1,0.3,1)' }).finished.then(() => ghost.remove());
}
