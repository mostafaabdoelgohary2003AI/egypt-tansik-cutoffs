'use client';
import { useEffect, useMemo, useState } from 'react';
import { api } from '../lib/api';
import TrendChart from '../components/TrendChart';
import ScoreBar from '../components/ScoreBar';

const STREAM_LABEL = { biology: 'علمي علوم', math: 'علمي رياضة', arts: 'أدبي' };

export default function Page() {
  const [meta, setMeta] = useState(null);
  const [score, setScore] = useState(85);
  const [stream, setStream] = useState('biology');
  const [year, setYear] = useState(2026);
  const [type, setType] = useState('حكومي');
  const [governorate, setGovernorate] = useState('');
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const [picked, setPicked] = useState(null);
  const [trend, setTrend] = useState(null);
  const [compare, setCompare] = useState(null);
  const [forecast, setForecast] = useState(null);
  const [yearA, setYearA] = useState(2024);
  const [yearB, setYearB] = useState(2026);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    api.meta().then((m) => {
      setMeta(m);
      const years = m.years.filter((y) => y.system === 'new').map((y) => y.year);
      setYear(Math.max(...years));
      setYearA(Math.max(...years) - 2);
      setYearB(Math.max(...years));
    }).catch((e) => setError(String(e.message || e)));
  }, []);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    const params = { score, stream, year, system: 'new' };
    if (type) params.type = type;
    if (governorate) params.governorate = governorate;
    api.eligibility(params)
      .then((d) => { if (alive) { setData(d); setError(''); } })
      .catch((e) => { if (alive) { setData(null); setError(String(e.message || e)); } })
      .finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; };
  }, [score, stream, year, type, governorate]);

  useEffect(() => {
    if (!picked) return;
    let alive = true;
    const p = { faculty: picked.faculty, university: picked.university, stream };
    Promise.all([
      api.trend(p).catch(() => null),
      api.forecast(p).catch(() => null),
    ]).then(([t, f]) => { if (alive) { setTrend(t); setForecast(f); } });
    return () => { alive = false; };
  }, [picked, stream]);

  useEffect(() => {
    if (!picked) return;
    let alive = true;
    api.compare({ ...picked, stream, year_a: yearA, year_b: yearB })
      .then((c) => { if (alive) setCompare(c); })
      .catch(() => { if (alive) setCompare(null); });
    return () => { alive = false; };
  }, [picked, stream, yearA, yearB]);

  const years = useMemo(
    () => (meta ? meta.years.filter((y) => y.system === 'new').map((y) => y.year) : []),
    [meta]
  );

  const summaryText = useMemo(() => {
    if (!data) return '';
    const lines = [
      `تنسيق ${year} — ${STREAM_LABEL[stream]} — مجموع ${score}%`,
      `مؤهل لـ ${data.qualified} كلية من ${data.considered}`,
      ...data.rows.slice(0, 25).map(
        (r) => `• ${r.faculty} — ${r.university} (${r.governorate || '-'}) حد أدنى ${r.min_pct}%`
      ),
      'المصدر: tansik.digital.gov.eg',
    ];
    return lines.join('\n');
  }, [data, year, stream, score]);

  async function copy() {
    try {
      await navigator.clipboard.writeText(summaryText);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch { setCopied(false); }
  }

  return (
    <main className="wrap">
      <header className="top">
        <h1>تنسيق مصر — أرقام القبول الرسمية</h1>
        <p className="sub">
          كل رقم هنا منشور رسميًا على بوابة التنسيق الحكومية (tansik.digital.gov.eg)، ومحفوظ بنسخته الخام.
          مجموعك → كل كلية كنت هتتقبل فيها، واتجاه كل كلية عبر السنين. التوقع لسنة قادمة موسوم صريح إنه استقراء.
        </p>
      </header>

      <section className="grid controls card no-print">
        <div>
          <label>مجموعك (%)</label>
          <input type="number" min="50" max="100" step="0.5" value={score}
                 onChange={(e) => setScore(Number(e.target.value))} />
          <input type="range" min="50" max="100" step="0.5" value={score}
                 onChange={(e) => setScore(Number(e.target.value))} />
        </div>
        <div>
          <label>الشعبة</label>
          <select value={stream} onChange={(e) => setStream(e.target.value)}>
            <option value="biology">علمي علوم</option>
            <option value="math">علمي رياضة</option>
            <option value="arts">أدبي</option>
          </select>
        </div>
        <div>
          <label>السنة</label>
          <select value={year} onChange={(e) => setYear(Number(e.target.value))}>
            {years.map((y) => <option key={y} value={y}>{y}</option>)}
          </select>
        </div>
        <div>
          <label>نوع الجامعة</label>
          <select value={type} onChange={(e) => setType(e.target.value)}>
            <option value="">كل الأنواع</option>
            {['حكومي', 'أهلي', 'خاص', 'تكنولوجي', 'معهد'].map((t) =>
              <option key={t} value={t}>{t}</option>)}
          </select>
        </div>
        <div>
          <label>المحافظة</label>
          <select value={governorate} onChange={(e) => setGovernorate(e.target.value)}>
            <option value="">كل المحافظات</option>
            {(meta?.governorates || []).map((g) => <option key={g} value={g}>{g}</option>)}
          </select>
        </div>
      </section>

      {error && <p className="err">تعذّر تحميل البيانات: {error}</p>}

      {data && (
        <section className="grid" style={{ marginTop: 14 }}>
          <div className="grid kpis">
            <div className="kpi"><div className="n">{data.qualified}</div><div className="l">كلية مؤهلة لمجموعك</div></div>
            <div className="kpi"><div className="n">{data.not_qualified}</div><div className="l">كلية أعلى من مجموعك</div></div>
            <div className="kpi"><div className="n">{data.percentile_rank}%</div><div className="l">موضعك بين حدود القبول</div></div>
            <div className="kpi"><div className="n">{year}</div><div className="l">سنة التنسيق المنشورة</div></div>
          </div>

          <div className="card">
            <ScoreBar score={score} considered={data.considered} qualified={data.qualified} />
          </div>

          <div className="grid split">
            <div className="card">
              <div className="row" style={{ justifyContent: 'space-between' }}>
                <h2>الكليات المؤهلة لمجموعك</h2>
                <div className="row no-print">
                  <button className="ghost" onClick={copy}>{copied ? 'تم النسخ ✓' : 'نسخ النتيجة'}</button>
                  <button className="ghost" onClick={() => window.print()}>تصدير PDF</button>
                </div>
              </div>
              <div className="scroll">
                <table>
                  <thead>
                    <tr><th>الكلية</th><th>الجامعة</th><th>المحافظة</th><th>النوع</th><th>الحد الأدنى</th></tr>
                  </thead>
                  <tbody>
                    {data.rows.map((r, i) => (
                      <tr key={i} onClick={() => setPicked(r)} style={{ cursor: 'pointer' }}>
                        <td>{r.faculty}</td>
                        <td>{r.university}</td>
                        <td className="small">{r.governorate || '-'}</td>
                        <td><span className="pill">{r.university_type}</span></td>
                        <td>{r.min_pct}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="note" style={{ marginTop: 8 }}>
                اضغط على أي كلية تشوف اتجاهها عبر السنين ومقارنة سنتين وتوقع السنة الجاية.
                الأنواع لا تُقارن مع بعضها: الحكومي والأهلي والخاص والتكنولوجي والمعاهد منفصلة.
              </p>
            </div>

            <div className="card">
              <h2>اتجاه الكلية</h2>
              {!picked && <p className="note">اختر كلية من الجدول.</p>}
              {picked && (
                <>
                  <p className="small" style={{ marginTop: 0 }}>
                    {picked.faculty} — {picked.university} · {STREAM_LABEL[stream]}
                  </p>
                  {trend && (
                    <>
                      <TrendChart points={trend.points} forecast={forecast} />
                      <p className="small">
                        من {trend.first_year} إلى {trend.last_year}: تغيّر {trend.change_pp > 0 ? '+' : ''}{trend.change_pp} نقطة مئوية.
                      </p>
                    </>
                  )}
                  {forecast && (
                    <p className="note">
                      <span className="pill warn">استقراء</span>{' '}
                      توقع {forecast.forecast_year}: {forecast.forecast_pct}% ± {forecast.error_band_pp} نقطة.
                      الأساس: آخر رقم منشور ({forecast.last_published_year}). ده مش رقم رسمي.
                    </p>
                  )}
                  {!trend && !forecast && <p className="note">لا يوجد سجل منشور لهذه الكلية.</p>}
                </>
              )}
            </div>
          </div>

          {picked && (
            <div className="card">
              <h2>مقارنة سنتين</h2>
              <div className="row no-print" style={{ marginBottom: 10 }}>
                <select value={yearA} onChange={(e) => setYearA(Number(e.target.value))}>
                  {years.map((y) => <option key={y} value={y}>{y}</option>)}
                </select>
                <span className="small">مقابل</span>
                <select value={yearB} onChange={(e) => setYearB(Number(e.target.value))}>
                  {years.map((y) => <option key={y} value={y}>{y}</option>)}
                </select>
              </div>
              {compare ? (
                <table>
                  <thead><tr><th>السنة</th><th>الحد الأدنى</th><th>المجموع الكلي</th></tr></thead>
                  <tbody>
                    <tr><td>{compare.a.year}</td><td>{compare.a.min_pct}%</td><td>{compare.a.total_marks}</td></tr>
                    <tr><td>{compare.b.year}</td><td>{compare.b.min_pct}%</td><td>{compare.b.total_marks}</td></tr>
                  </tbody>
                </table>
              ) : <p className="note">لا تتوفر سنة من السنتين المختارتين لهذه الكلية.</p>}
              {compare && (
                <p className="small">
                  الفرق: {compare.delta_pp > 0 ? '+' : ''}{compare.delta_pp} نقطة مئوية
                  ({compare.a.year} → {compare.b.year}).
                </p>
              )}
            </div>
          )}

          <p className="note">
            المصدر: بوابة الحكومة المصرية للتنسيق — بيانات الحد الأدنى للقبول، محفوظة بنسختها الخام مع بصمة لكل صفحة.
            الأرقام المنشورة فقط؛ أي رقم لسنة قادمة موسوم «استقراء» ومعه هامش خطأه.
          </p>
        </section>
      )}
    </main>
  );
}
