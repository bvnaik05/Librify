    async function loadSession() {
      const res = await fetch('/api/session');
      const data = await res.json();
      if (!data.logged_in) { window.location = '/login'; return; }
      document.getElementById('user-info').textContent = data.full_name + ' · ' + data.role;
      window._session = data;
    }

    async function logout() {
      await fetch('/api/auth/logout', { method: 'POST' });
      window.location = '/login';
    }

    function showToast(msg, type = 'success') {
      const t = document.getElementById('toast');
      t.textContent = msg;
      t.className = 'toast-' + type;
      t.id = 'toast';
      setTimeout(() => { t.classList.add('hidden'); }, 3500);
    }

    // Promise-based replacement for native confirm(). Resolves true/false.
    //   await confirmDialog({ title, text, confirmText, danger })
    // Also accepts confirmDialog('message') for a quick call.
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
        // Capture phase so our Escape handler wins before the global one.
        document.addEventListener('keydown', onKey, true);
      });
    }
    window.confirmDialog = confirmDialog;

    function fmtDate(s) {
      if (!s) return '—';
      const clean = /^\d{4}-\d{2}-\d{2}$/.test(s) ? s + 'T00:00:00' : s;
      const d = new Date(clean);
      if (isNaN(d)) return '—';
      return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
    }

    // Same house date style as fmtDate, with a 24h time appended. Audit
    // timestamps are stored in UTC (SQLite CURRENT_TIMESTAMP), so treat a
    // space-separated 'YYYY-MM-DD HH:MM:SS' string as UTC before formatting.
    function fmtDateTime(s) {
      if (!s) return '—';
      let d;
      if (/^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}/.test(s)) {
        d = new Date(s.replace(' ', 'T') + 'Z');
      } else {
        d = new Date(s);
      }
      if (isNaN(d)) return '—';
      const day = d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
      const time = d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', hour12: false });
      return day + ' · ' + time;
    }

    async function api(path, options = {}) {
      const res = await fetch('/api' + path, {
        headers: { 'Content-Type': 'application/json' },
        ...options
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'Request failed');
      return data;
    }

    if (window.LIBRIFY_DEBUG) {
    // Dev only: auto-reload when the Flask dev server restarts. Gated behind
    // DEBUG so production doesn't poll every 1.5s or reload on a transient blip.
    // Never reload while a long operation (e.g. an OCR bill scan) is running —
    // a mid-flight reload would abort its request and surface a "network error".
    // Also require two consecutive misses before declaring the server down, so a
    // single slow heartbeat doesn't trigger a spurious reload.
    let _downStreak = 0;
    setInterval(async () => {
      if (window._busy) return;
      try {
        await fetch('/api/session', { cache: 'no-store' });
        if (_downStreak >= 2) { location.reload(); }
        _downStreak = 0;
      } catch { _downStreak++; }
    }, 1500);
    }

    loadSession();

    // ── Members attention badge (membership payments to verify) ───────
    // Shown on the Members nav item across every console page so a waiting
    // payment is never missed. Pages that act on the queue (dashboard,
    // members) call window.refreshMembersBadge() to update it immediately.
    async function refreshMembersBadge() {
      const badge = document.getElementById('members-badge');
      if (!badge) return;
      let count = 0;
      try { count = (await api('/members/pending')).length; } catch (e) { return; }
      if (count > 0) {
        badge.textContent = count > 99 ? '99+' : count;
        badge.style.display = '';
      } else {
        badge.style.display = 'none';
      }
    }
    window.refreshMembersBadge = refreshMembersBadge;
    refreshMembersBadge();
    setInterval(refreshMembersBadge, 30000);   // keep fresh while the tab is open

    // ── Modal ergonomics (global) ────────────────────────────────────
    // Any `.modal-overlay` can be dismissed with Escape or a backdrop
    // click, not just its ✕ button. Pages that need cleanup on close keep
    // their own close handlers and reset state when the modal is reopened.
    function dismissModal(el) { if (el) el.classList.add('hidden'); }

    // ── Mobile sidebar drawer ─────────────────────────────────────────
    // Toggles the off-canvas sidebar and its backdrop below 900px. Pass an
    // explicit boolean to force open/closed (backdrop + close buttons do).
    function toggleSidebar(force) {
      const side = document.getElementById('app-sidebar');
      const backdrop = document.getElementById('sidebar-backdrop');
      const btn = document.getElementById('sidebar-toggle');
      const open = force !== undefined ? force : !side.classList.contains('open');
      side.classList.toggle('open', open);
      backdrop.classList.toggle('show', open);
      if (btn) btn.setAttribute('aria-expanded', open ? 'true' : 'false');
      document.body.style.overflow = open ? 'hidden' : '';
    }
    // Tapping a nav destination closes the drawer (the page then navigates).
    document.querySelectorAll('#app-sidebar .nav-link').forEach(a =>
      a.addEventListener('click', () => toggleSidebar(false)));
    // Returning to desktop width must not leave the page scroll-locked.
    window.addEventListener('resize', () => { if (window.innerWidth > 900) toggleSidebar(false); });

    document.addEventListener('keydown', (e) => {
      if (e.key !== 'Escape') return;
      // Escape closes the drawer first if it is open, else the top modal.
      if (document.getElementById('app-sidebar').classList.contains('open')) { toggleSidebar(false); return; }
      const open = [...document.querySelectorAll('.modal-overlay:not(.hidden)')].pop();
      dismissModal(open);
    });
    document.addEventListener('mousedown', (e) => {
      if (e.target.classList && e.target.classList.contains('modal-overlay')) dismissModal(e.target);
    });
