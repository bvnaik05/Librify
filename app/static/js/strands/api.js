// Thin API layer for Strands. Reuses the portal's authenticated fetch helper
// (papi, defined in portal/base.html) so cookies + error handling are shared.

function papi(path, opts = {}) {
  if (window.papi) return window.papi(path, opts);
  // Fallback if the global helper isn't present for any reason.
  return fetch('/portal' + path, {
    headers: { 'Content-Type': 'application/json' }, ...opts,
  }).then(async r => {
    const data = await r.json();
    if (!r.ok) throw new Error(data.error || 'Request failed');
    return data;
  });
}

export const api = {
  puzzle: () => papi('/api/wordplay/strands'),
  submit: (payload) => papi('/api/wordplay/strands', { method: 'POST', body: JSON.stringify(payload) }),
  leaderboard: () => papi('/api/wordplay/strands/leaderboard'),
  stats: () => papi('/api/wordplay/strands/stats'),
};
