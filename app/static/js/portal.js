async function papi(path, opts={}) {
  const res = await fetch('/portal' + path, { headers: { 'Content-Type': 'application/json' }, ...opts });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || 'Request failed');
  return data;
}

function showToast(msg, type='success') {
  const t = document.getElementById('toast');
  t.textContent = msg; t.className = 'toast toast-' + type;
  setTimeout(() => t.classList.add('hidden'), 3500);
}

function fmtDate(s) {
  if (!s) return '—';
  const clean = /^\d{4}-\d{2}-\d{2}$/.test(s) ? s + 'T00:00:00' : s;
  const d = new Date(clean);
  if (isNaN(d)) return '—';
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
}

async function logout() {
  await fetch('/portal/auth/logout', { method: 'POST' });
  window.location = '/portal/login';
}

// Promise-based replacement for native confirm(). Resolves true/false.
function confirmDialog(opts) {
  if (typeof opts === 'string') opts = { text: opts };
  opts = opts || {};
  const overlay = document.getElementById('global-confirm');
  const okBtn = document.getElementById('gc-confirm');
  const noBtn = document.getElementById('gc-cancel');
  document.getElementById('gc-title').textContent = opts.title || 'Are you sure?';
  document.getElementById('gc-text').textContent = opts.text || '';
  okBtn.textContent = opts.confirmText || 'Confirm';
  okBtn.style.background = opts.danger ? '#7f1d1d' : '#111';
  overlay.classList.remove('hidden');
  okBtn.focus();
  return new Promise(resolve => {
    function close(result) {
      overlay.classList.add('hidden');
      okBtn.removeEventListener('click', onOk);
      noBtn.removeEventListener('click', onNo);
      overlay.removeEventListener('mousedown', onBackdrop);
      document.removeEventListener('keydown', onKey, true);
      resolve(result);
    }
    function onOk() { close(true); }
    function onNo() { close(false); }
    function onBackdrop(e) { if (e.target === overlay) close(false); }
    function onKey(e) {
      if (e.key === 'Escape') { e.stopPropagation(); close(false); }
      else if (e.key === 'Enter') { e.preventDefault(); close(true); }
    }
    okBtn.addEventListener('click', onOk);
    noBtn.addEventListener('click', onNo);
    overlay.addEventListener('mousedown', onBackdrop);
    document.addEventListener('keydown', onKey, true);
  });
}
window.confirmDialog = confirmDialog;

// Nav identity is rendered server-side from the session — no extra API call.

// ── Modal ergonomics (global) ────────────────────────────────────
// Dismiss any `.modal-overlay` with Escape or a backdrop click.
function dismissModal(el) { if (el) el.classList.add('hidden'); }
document.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape') return;
  dismissModal([...document.querySelectorAll('.modal-overlay:not(.hidden)')].pop());
});
document.addEventListener('mousedown', (e) => {
  if (e.target.classList && e.target.classList.contains('modal-overlay')) dismissModal(e.target);
});
