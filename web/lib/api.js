const base = '';

async function get(path) {
  const res = await fetch(base + path, { headers: { accept: 'application/json' } });
  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(text || `HTTP ${res.status}`);
  }
  return res.json();
}

export const api = {
  meta: () => get('/api/meta'),
  universities: (params) => get('/api/universities?' + new URLSearchParams(params)),
  eligibility: (params) => get('/api/eligibility?' + new URLSearchParams(params)),
  trend: (params) => get('/api/trend?' + new URLSearchParams(params)),
  compare: (params) => get('/api/compare?' + new URLSearchParams(params)),
  forecast: (params) => get('/api/forecast?' + new URLSearchParams(params)),
};
