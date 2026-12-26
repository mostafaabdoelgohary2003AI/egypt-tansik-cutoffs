// Two backends, one interface:
//  - live:  the FastAPI service in api/main.py (default, same origin)
//  - static: a prebuilt data.json, filtered in the browser (NEXT_PUBLIC_STATIC=1,
//            used for the GitHub Pages demo build)
const STATIC = process.env.NEXT_PUBLIC_STATIC === '1';
const BASE = process.env.NEXT_PUBLIC_BASE_PATH || '';

async function get(path) {
  const res = await fetch(BASE + path, { headers: { accept: 'application/json' } });
  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(text || `HTTP ${res.status}`);
  }
  return res.json();
}

let cache = null;
async function data() {
  if (!cache) cache = await get('/data.json');
  return cache;
}

const pick = (d, k, i) => d[k][i];

async function staticEligibility({ score, stream, year, system = 'new', type = '', governorate = '' }) {
  const d = await data();
  const rows = [];
  for (const r of d.rows) {
    const [ry, rsystem, rstream, fac, uni, gov, utype, pct, raw, mode, src, fam] = r;
    if (ry !== Number(year) || rsystem !== system || rstream !== stream || mode !== 'regular') continue;
    if (type && pick(d.dict, 'utype', utype) !== type) continue;
    if (governorate && pick(d.dict, 'gov', gov) !== governorate) continue;
    rows.push({
      faculty: pick(d.dict, 'faculty', fac), family: pick(d.dict, 'family', fam),
      university: pick(d.dict, 'university', uni), governorate: pick(d.dict, 'gov', gov) || null,
      university_type: pick(d.dict, 'utype', utype), min_pct: pct, min_score: raw,
      admission_mode: mode, source_url: pick(d.dict, 'src', src),
    });
  }
  if (!rows.length) throw new Error('no cut-offs for that year/stream');
  rows.sort((a, b) => b.min_pct - a.min_pct);
  const qualified = rows.filter((r) => r.min_pct <= score);
  return {
    score, year: Number(year), stream, considered: rows.length, qualified: qualified.length,
    not_qualified: rows.length - qualified.length,
    percentile_rank: Math.round((1000 * qualified.length) / rows.length) / 10,
    rows: qualified.slice(0, 400),
  };
}

async function staticSeries({ faculty, university, stream = 'biology', system = 'new' }) {
  const d = await data();
  const pts = [];
  for (const r of d.rows) {
    if (r[1] !== system || r[2] !== stream) continue;
    if (pick(d.dict, 'faculty', r[3]) !== faculty) continue;
    if (pick(d.dict, 'university', r[4]) !== university) continue;
    const total = (d.meta.years.find((y) => y.year === r[0] && y.system === r[1]) || {}).total_marks;
    pts.push({ year: r[0], system: r[1], min_score: r[8], min_pct: r[7], total_marks: total,
               source_url: pick(d.dict, 'src', r[10]) });
  }
  pts.sort((a, b) => a.year - b.year);
  return pts;
}

export const api = {
  meta: () => (STATIC ? data().then((d) => d.meta) : get('/api/meta')),
  universities: (params) => get('/api/universities?' + new URLSearchParams(params)),

  eligibility: (params) => (STATIC ? staticEligibility(params) : get('/api/eligibility?' + new URLSearchParams(params))),

  trend: async (params) => {
    if (!STATIC) return get('/api/trend?' + new URLSearchParams(params));
    const points = await staticSeries(params);
    if (!points.length) throw new Error('no published cut-off for this combination');
    return { ...params, points, first_year: points[0].year, last_year: points[points.length - 1].year,
             change_pp: Math.round((points[points.length - 1].min_pct - points[0].min_pct) * 100) / 100 };
  },

  compare: async (params) => {
    if (!STATIC) return get('/api/compare?' + new URLSearchParams(params));
    const points = await staticSeries(params);
    const byYear = Object.fromEntries(points.map((p) => [p.year, p]));
    const years = points.map((p) => p.year);
    const a = byYear[params.year_a] || byYear[years[years.length - 2]];
    const b = byYear[params.year_b] || byYear[years[years.length - 1]];
    if (!a || !b) throw new Error('one of the years has no published cut-off');
    return { ...params, a, b, delta_pp: Math.round((b.min_pct - a.min_pct) * 100) / 100 };
  },

  forecast: async (params) => {
    if (!STATIC) return get('/api/forecast?' + new URLSearchParams(params));
    const points = await staticSeries(params);
    if (!points.length) throw new Error('no published cut-off for this combination');
    const last = points[points.length - 1];
    return { ...params, last_published_year: last.year, last_published_pct: last.min_pct,
             forecast_year: last.year + 1, forecast_pct: last.min_pct, error_band_pp: 2.24,
             basis: 'persistence: last published cut-off', label: 'extrapolation, not a published figure' };
  },
};
