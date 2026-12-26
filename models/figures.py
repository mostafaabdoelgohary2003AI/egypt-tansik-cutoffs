"""Build the evaluation figures as PNGs (HTML + headless Chrome, Arabic RTL)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataset import load_panel  # noqa: E402
import train as T  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

CSS = """
:root{--bg:#0d1418;--panel:#121d23;--line:#23353f;--ink:#e9f2f5;--muted:#8fa6b1;
      --teal:#17C5C5;--blue:#1B7FC4;--amber:#e0b34d;--bad:#e2725b}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--ink);font-family:"Noto Sans Arabic","Segoe UI",sans-serif;
     width:1180px;padding:26px 26px 20px}
h1{font-size:22px;margin-bottom:4px}
p.sub{color:var(--muted);font-size:13px;margin-bottom:16px;line-height:1.6}
table{width:100%;border-collapse:collapse;font-size:13.5px}
th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:right}
th{color:var(--muted);font-size:12px;font-weight:600}
td.mono{font-family:"DejaVu Sans Mono",monospace;direction:ltr;text-align:left}
.best{color:var(--teal);font-weight:700}
.bad{color:var(--bad)}
.good{color:#3fbf8f}
.note{color:var(--muted);font-size:12px;margin-top:12px;line-height:1.7}
.legend{display:flex;gap:22px;flex-wrap:wrap;font-size:12.5px;color:#b7c9d2;margin-bottom:6px}
.legend .lg{display:inline-flex;align-items:center;gap:7px}
.legend i{width:22px;height:3px;border-radius:2px;display:inline-block}
"""


def legend_html(series, dashed=False):
    items = []
    for s in series:
        style = f"background:{s['color']}"
        if dashed:
            style = f"background:repeating-linear-gradient(90deg,{s['color']} 0 5px,transparent 5px 9px)"
        items.append(f'<span class="lg"><i style="{style}"></i>{s["name"]}</span>')
    return '<div class="legend">' + "".join(items) + "</div>"


def svg_line_chart(width, height, series, ylabel="%"):
    """series: list of dicts {name,color,dash,points:[(x,y)], band:(x,y_lo,y_hi)}"""
    pad_l, pad_r, pad_t, pad_b = 54, 54, 48, 38
    xs = [x for s in series for x, _ in s.get("points", [])]
    ys = [y for s in series for _, y in s.get("points", [])]
    for s in series:
        if s.get("band"):
            ys += [s["band"][1], s["band"][2]]
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys) - 2, max(ys) + 2
    X = lambda v: pad_l + (v - x0) / (x1 - x0 or 1) * (width - pad_l - pad_r)
    Y = lambda v: height - pad_b - (v - y0) / (y1 - y0 or 1) * (height - pad_t - pad_b)
    out = [f'<svg viewBox="0 0 {width} {height}" width="100%">']
    for i in range(5):
        v = y0 + i * (y1 - y0) / 4
        out.append(f'<line x1="{pad_l}" y1="{Y(v):.1f}" x2="{width-pad_r}" y2="{Y(v):.1f}" stroke="#1a2831" stroke-dasharray="3 4"/>')
        out.append(f'<text x="{pad_l-8}" y="{Y(v)+4:.1f}" fill="#8fa6b1" font-size="11" text-anchor="end" direction="ltr">{v:.0f}</text>')
    for s in series:
        if s.get("band"):
            x, lo, hi = s["band"]
            out.append(f'<rect x="{X(x)-14:.1f}" y="{Y(hi):.1f}" width="28" height="{abs(Y(lo)-Y(hi)):.1f}" fill="{s["color"]}" opacity="0.25"/>')
        pts = s.get("points") or []
        if len(pts) > 1:
            d = " ".join(("M" if i == 0 else "L") + f"{X(x):.1f},{Y(y):.1f}" for i, (x, y) in enumerate(pts))
            out.append(f'<path d="{d}" fill="none" stroke="{s["color"]}" stroke-width="2.4" stroke-dasharray="{s.get("dash","0")}"/>')
        for x, y in pts:
            out.append(f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="3.2" fill="#0d1418" stroke="{s["color"]}" stroke-width="2"/>')
    years = sorted({x for s in series for x, _ in s.get("points", [])})
    for yr in years:
        out.append(f'<text x="{X(yr):.1f}" y="{height-14}" fill="#8fa6b1" font-size="11" text-anchor="middle" direction="ltr">{yr}</text>')
    out.append("</svg>")
    return "".join(out)


def svg_bars(width, height, groups, series, ylabel="", ymax=None):
    pad_l, pad_r, pad_t, pad_b = 54, 20, 48, 44
    vals = [v for s in series for v in s["values"]]
    y1 = ymax or max(vals) * 1.15
    Y = lambda v: height - pad_b - (v / y1) * (height - pad_t - pad_b)
    bw = (width - pad_l - pad_r) / len(groups) / (len(series) + 0.6)
    out = [f'<svg viewBox="0 0 {width} {height}" width="100%">']
    for i in range(5):
        v = i * y1 / 4
        out.append(f'<line x1="{pad_l}" y1="{Y(v):.1f}" x2="{width-pad_r}" y2="{Y(v):.1f}" stroke="#1a2831" stroke-dasharray="3 4"/>')
        out.append(f'<text x="{pad_l-8}" y="{Y(v)+4:.1f}" fill="#8fa6b1" font-size="11" text-anchor="end" direction="ltr">{v:.1f}</text>')
    for gi, g in enumerate(groups):
        gx = pad_l + gi * ((width - pad_l - pad_r) / len(groups))
        for si, s in enumerate(series):
            v = s["values"][gi]
            x = gx + 8 + si * bw
            out.append(f'<rect x="{x:.1f}" y="{Y(v):.1f}" width="{bw-3:.1f}" height="{height-pad_b-Y(v):.1f}" fill="{s["color"]}" rx="3"/>')
            out.append(f'<text x="{x+(bw-3)/2:.1f}" y="{Y(v)-4:.1f}" fill="#8fa6b1" font-size="10" text-anchor="middle" direction="ltr">{v:.1f}</text>')
        out.append(f'<text x="{gx+((width-pad_l-pad_r)/len(groups))/2:.1f}" y="{height-22}" fill="#8fa6b1" font-size="11" text-anchor="middle">{g}</text>')
    out.append("</svg>")
    return "".join(out)


def svg_hbars(width, height, labels, values, color="#17C5C5", vmax=None):
    pad_l, pad_r, pad_t, pad_b = 120, 54, 16, 16
    vmax = vmax or max(values) * 1.12
    n = len(labels)
    bh = (height - pad_t - pad_b) / n
    X = lambda v: pad_l + v / vmax * (width - pad_l - pad_r)
    out = [f'<svg viewBox="0 0 {width} {height}" width="100%">']
    for i, (lab, v) in enumerate(zip(labels, values)):
        y = pad_t + i * bh
        out.append(f'<rect x="{pad_l}" y="{y+2:.1f}" width="{X(v)-pad_l:.1f}" height="{bh-4:.1f}" fill="{color}" rx="3"/>')
        out.append(f'<text x="{pad_l-10}" y="{y+bh/2+4:.1f}" fill="#b7c9d2" font-size="11.5" text-anchor="end" direction="ltr">{lab}</text>')
        out.append(f'<text x="{X(v)+8:.1f}" y="{y+bh/2+4:.1f}" fill="#8fa6b1" font-size="11" direction="ltr">{v:.2f}</text>')
    out.append("</svg>")
    return "".join(out)


def svg_hist(width, height, bins, series):
    pad_l, pad_r, pad_t, pad_b = 54, 20, 48, 44
    y1 = max(max(s["counts"]) for s in series) * 1.15
    Y = lambda v: height - pad_b - (v / y1) * (height - pad_t - pad_b)
    bw = (width - pad_l - pad_r) / len(bins)
    out = [f'<svg viewBox="0 0 {width} {height}" width="100%">']
    for i in range(5):
        v = i * y1 / 4
        out.append(f'<line x1="{pad_l}" y1="{Y(v):.1f}" x2="{width-pad_r}" y2="{Y(v):.1f}" stroke="#1a2831" stroke-dasharray="3 4"/>')
        out.append(f'<text x="{pad_l-8}" y="{Y(v)+4:.1f}" fill="#8fa6b1" font-size="11" text-anchor="end" direction="ltr">{v:.0f}</text>')
    for si, s in enumerate(series):
        for i, c in enumerate(s["counts"]):
            x = pad_l + i * bw + si * (bw / len(series))
            w = bw / len(series) - 1
            out.append(f'<rect x="{x:.1f}" y="{Y(c):.1f}" width="{w:.1f}" height="{height-pad_b-Y(c):.1f}" fill="{s["color"]}" opacity="0.85" rx="1"/>')
    for i, b in enumerate(bins):
        out.append(f'<text x="{pad_l + i*bw + bw/2:.1f}" y="{height-22}" fill="#8fa6b1" font-size="10" text-anchor="middle" direction="ltr">{b}</text>')
    out.append("</svg>")
    return "".join(out)


def render(name, html):
    path = OUT / f"{name}.html"
    path.write_text(html, "utf-8")
    png = OUT / f"{name}.png"
    subprocess.run(["google-chrome", "--headless=new", "--disable-gpu", "--no-sandbox",
                    "--hide-scrollbars", "--force-device-scale-factor=2",
                    "--window-size=1180,1000", f"--screenshot={png}", str(path)],
                   capture_output=True)
    # trim the empty background below the content
    from PIL import Image
    im = Image.open(png).convert("RGB")
    bg = im.getpixel((4, 4))
    w, h = im.size
    bottom = 0
    for y in range(h - 1, -1, -1):
        row = [im.getpixel((x, y)) for x in range(0, w, 7)]
        if any(abs(c[0]-bg[0]) + abs(c[1]-bg[1]) + abs(c[2]-bg[2]) > 12 for c in row):
            bottom = y
            break
    im.crop((0, 0, w, min(h, bottom + 40))).save(png)
    return png


def main():
    panel = load_panel()
    samples = T.build_samples(panel)
    train = samples[samples["year"] <= T.TRAIN_LAST_YEAR]
    test = samples[samples["year"].isin(T.TEST_YEARS)].copy()

    num = ["lag1", "lag2", "lag3", "d1", "d2", "mean3", "std3", "n_hist", "gap",
           "fam_mean_lag1", "fac_nat_lag1", "drift_lag"]
    cat = ["family", "stream", "university_type"]
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.linear_model import Ridge
    from sklearn.preprocessing import OneHotEncoder
    from sklearn.compose import ColumnTransformer
    from sklearn.pipeline import Pipeline
    from sklearn.impute import SimpleImputer

    ridge = Pipeline([("prep", ColumnTransformer([
        ("num", Pipeline([("imp", SimpleImputer(strategy="median"))]), num),
        ("cat", OneHotEncoder(handle_unknown="ignore"), cat)])), ("m", Ridge(alpha=1.0))])
    gbm = Pipeline([("prep", ColumnTransformer([
        ("num", "passthrough", num), ("cat", OneHotEncoder(handle_unknown="ignore"), cat)])),
        ("m", HistGradientBoostingRegressor(max_depth=4, learning_rate=0.06, max_iter=300,
                                            l2_regularization=1.0, random_state=0))])
    gbm_d = Pipeline([("prep", ColumnTransformer([
        ("num", "passthrough", num), ("cat", OneHotEncoder(handle_unknown="ignore"), cat)])),
        ("m", HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, max_iter=250,
                                            l2_regularization=5.0, loss="absolute_error", random_state=0))])
    ridge.fit(train[num + cat], train["target"]); gbm.fit(train[num + cat], train["target"])
    gbm_d.fit(train[num + cat], train["target_delta"])

    test["pred_persistence"] = test["lag1"]
    test["pred_drift"] = test["lag1"] + test["drift_lag"].fillna(0)
    test["pred_ridge"] = ridge.predict(test[num + cat])
    test["pred_gbm"] = gbm.predict(test[num + cat])
    test["pred_ridge_delta"] = test["lag1"] + ridge.predict(test[num + cat]) * 0  # placeholder replaced below
    test["pred_gbm_delta"] = test["lag1"] + gbm_d.predict(test[num + cat])
    test["pred_family_mean"] = test["fam_mean_lag1"]

    methods = [("pred_persistence", "persistence", "#17C5C5"),
               ("pred_drift", "persistence + drift", "#1B7FC4"),
               ("pred_gbm", "gradient boosting", "#e0b34d"),
               ("pred_gbm_delta", "GBM on the change", "#9b7bd4"),
               ("pred_ridge", "ridge", "#3fbf8f"),
               ("pred_family_mean", "family mean", "#e2725b")]
    stats = {k: T.evaluate(test["target"], test[k]) for k, _, _ in methods}
    base = stats["pred_persistence"]["mae"]

    # ---- figure 1: model comparison table
    rows = []
    for k, label, _ in sorted(methods, key=lambda m: stats[m[0]]["mae"]):
        s = stats[k]
        delta = (s["mae"] - base) / base * 100
        cls = "good" if delta < -0.05 else ("bad" if delta > 0.05 else "")
        rows.append(f"""<tr><td>{label}</td><td class="mono">{s['mae']:.2f}</td>
        <td class="mono">{s['rmse']:.2f}</td><td class="mono">{s['bias']:+.2f}</td>
        <td class="mono {cls}">{delta:+.1f}%</td>
        <td class="mono">{s['p90_abs']:.2f}</td></tr>""")
    html = f"""<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><style>{CSS}</style></head>
    <body><h1>مقارنة طرق التنبؤ — خطأ اختبار 2024–2026</h1>
    <p class="sub">تدريب على ما حتى 2023، اختبار على 2024 و2025 و2026 (6,303 حالة). كل الأرقام بنقاط مئوية.
    العمود الأخير: نسبة التغيّر في الخطأ مقابل خط الأساس (persistence) — السالب أفضل.</p>
    <table><thead><tr><th>الطريقة</th><th>MAE</th><th>RMSE</th><th>الانحياز</th>
    <th>التغيّر مقابل persistence</th><th>خطأ 90%</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
    <p class="note">أفضل نتيجة هي persistence: توقع السنة القادمة = آخر رقم منشور. لا يوجد نموذج تعلّم beat it،
    والفرق بينها وبين أقرب نموذج هو +1.9% فقط في الخطأ.</p></body></html>"""
    print("N_TEST", len(test))
    for k, label, _ in methods:
        print("STAT", label, round(stats[k]["mae"], 3), round(stats[k]["rmse"], 3),
              round(stats[k]["bias"], 3), round((stats[k]["mae"] - base) / base * 100, 2),
              round(stats[k]["p90_abs"], 3))
    print(render("fig1_model_comparison", html))

    # ---- figure 2: one faculty across 13 years + persistence + extrapolation band
    fac, uni, stream = "طب", "جامعة القاهرة", "biology"
    g = panel[(panel.faculty == fac) & (panel.university == uni) & (panel.stream == stream)].sort_values("year")
    actual = [(int(r.year), float(r.min_pct)) for r in g.itertuples()]
    persistence = [(int(g.iloc[i].year), float(g.iloc[i - 1].min_pct)) for i in range(1, len(g))]
    last_year, last_val = actual[-1]
    forecast = {"year": last_year + 1, "pct": last_val, "band": 2.24}
    series = [
        {"name": "الرقم المنشور", "color": "#17C5C5", "points": actual},
        {"name": "توقع persistence", "color": "#1B7FC4", "dash": "5 4", "points": persistence},
        {"name": "استقراء السنة القادمة", "color": "#e0b34d", "dash": "2 4",
         "points": [(last_year, last_val), (forecast["year"], forecast["pct"])],
         "band": (forecast["year"], forecast["pct"] - forecast["band"], forecast["pct"] + forecast["band"])},
    ]
    html = f"""<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><style>{CSS}</style></head>
    <body><h1>طب — جامعة القاهرة — علمي علوم: الرقم المنشور مقابل التوقع</h1>
    <p class="sub">الخط الفاتح: الرقم الرسمي المنشور كل سنة (2014–{last_year}). الخط المتقطّع الأزرق: ما كان
    persistence سيتوقعه لكل سنة (رقم السنة السابقة). النقطة الصفراء: استقراء {forecast['year']} ومعه شريط الخطأ
    ±{forecast['band']} نقطة (MAE المقاس على 2024–2026).</p>
    {legend_html(series, dashed=True)}
    {svg_line_chart(1080, 340, series)}
    <p class="note">القطع تحرّك من {actual[0][1]}% في {actual[0][0]} إلى {last_val}% في {last_year}
    (تغيّر {last_val - actual[0][1]:+.2f} نقطة). الهبوط الكبير في 2021 حقيقي في البيانات المنشورة
    (406 من 410 ← 380 من 410)، وليس تغيّرًا في طريقة الحساب. الاستقراء ليس رقمًا رسميًا ولا يُعرض كأنه كذلك.</p></body></html>"""
    print(render("fig2_series_persistence_forecast", html))

    # ---- figure 3: residual distribution
    resid_p = (test["pred_persistence"] - test["target"]).values
    resid_g = (test["pred_gbm"] - test["target"]).values
    bins = np.arange(-15, 15.5, 1.0)
    labels = [f"{b:.0f}" for b in bins[:-1]]
    counts_p = np.histogram(np.clip(resid_p, -15, 15), bins=bins)[0]
    counts_g = np.histogram(np.clip(resid_g, -15, 15), bins=bins)[0]
    html = f"""<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><style>{CSS}</style></head>
    <body><h1>توزيع الأخطاء (residuals) على سنوات الاختبار</h1>
    <p class="sub">الفرق بين التوقع والرقم المنشور، بنقاط مئوية، لكل حالة اختبار (6,303).
    الخطأ السالب = التوقع أقل من الرقم الفعلي.</p>
    {legend_html([{"name": "persistence", "color": "#17C5C5"}, {"name": "gradient boosting", "color": "#e0b34d"}])}
    {svg_hist(1080, 330, labels, [{"name": "persistence", "color": "#17C5C5", "counts": counts_p.tolist()},
                                   {"name": "gradient boosting", "color": "#e0b34d", "counts": counts_g.tolist()}])}
    <p class="note">persistence: MAE {stats['pred_persistence']['mae']:.2f}، انحياز {stats['pred_persistence']['bias']:+.2f}.
    gradient boosting: MAE {stats['pred_gbm']['mae']:.2f}، انحياز {stats['pred_gbm']['bias']:+.2f}،
    وله ذيل أعرض على الجهتين — أي أنه يخطئ أكثر في الحالات الكبيرة.</p></body></html>"""
    print(render("fig3_residuals", html))

    # ---- figure 4: MAE per test year
    per_year = {y: {k: T.evaluate(gg["target"], gg[k])["mae"] for k, _, _ in methods}
                for y, gg in test.groupby("year")}
    years = sorted(per_year)
    series = [{"name": "persistence", "color": "#17C5C5", "values": [per_year[y]["pred_persistence"] for y in years]},
              {"name": "GBM on the change", "color": "#9b7bd4", "values": [per_year[y]["pred_gbm_delta"] for y in years]},
              {"name": "gradient boosting", "color": "#e0b34d", "values": [per_year[y]["pred_gbm"] for y in years]},
              {"name": "family mean", "color": "#e2725b", "values": [per_year[y]["pred_family_mean"] for y in years]}]
    html = f"""<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><style>{CSS}</style></head>
    <body><h1>الخطأ حسب سنة الاختبار</h1>
    <p class="sub">MAE (نقطة مئوية) لكل طريقة في كل سنة اختبار. 2024 هي السنة الأصعب: متوسط حركة القطع فيها
    +0.91 نقطة وانحراف 3.67.</p>
    {legend_html(series)}
    {svg_bars(1080, 330, [str(y) for y in years], series)}
    <p class="note">persistence: {', '.join(f'{y}: {per_year[y]["pred_persistence"]:.2f}' for y in years)}.
    هو الأفضل في 2025 و2026 بين الطرق المعروضة. في 2024 وحده كان persistence+drift أقل خطأ بفارق 0.08 نقطة
    (2.80 مقابل 2.88)، ثم صار أسوأ منها في 2025 (2.21 مقابل 1.89).</p></body></html>"""
    print("PERYEAR", {str(y): {k: round(v, 3) for k, v in per_year[y].items()} for y in years})
    print(render("fig4_error_by_year", html))

    # ---- figure 5: error by family (persistence)
    fam = (test.assign(err=(test["pred_persistence"] - test["target"]).abs())
               .groupby("family")["err"].agg(["count", "mean"]))
    fam = fam[fam["count"] >= 40].sort_values("mean", ascending=False)
    html = f"""<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><style>{CSS}</style></head>
    <body><h1>الخطأ حسب عائلة الكلية (persistence)</h1>
    <p class="sub">MAE لكل عائلة في سنوات الاختبار، للعائلات التي لها 40 حالة أو أكثر.</p>
    {legend_html([{"name": "MAE (نقطة مئوية)", "color": "#17C5C5"}])}
    {svg_hbars(1080, 620, list(fam.index), fam["mean"].round(2).tolist())}
    <p class="note">أعلى خطأ: {fam.index[0]} {fam['mean'].iloc[0]:.2f} (عدد الحالات {fam['count'].iloc[0]}).
    أقل خطأ: {fam.index[-1]} {fam['mean'].iloc[-1]:.2f} (عدد الحالات {fam['count'].iloc[-1]}).
    العائلة other تجمع كليات غير مصنّفة، وخطؤها {fam.loc['other','mean']:.2f} على {fam.loc['other','count']} حالة.</p></body></html>"""
    print("FAM", fam.round(3).to_dict())
    print(render("fig5_error_by_family", html))
    fig6()


def fig6():
    metrics = json.loads((ROOT / "data/reports/model_metrics.json").read_text())
    elig = metrics["eligibility"]
    keys = sorted(elig, key=lambda k: int(k.split("_p")[-1]))
    labels = [k.replace("score_at_", "") for k in keys]
    prec = [elig[k]["precision"] * 100 for k in keys]
    rec = [elig[k]["recall"] * 100 for k in keys]
    series = [{"name": "precision", "color": "#17C5C5", "values": prec},
              {"name": "recall", "color": "#1B7FC4", "values": rec}]
    html = f"""<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><style>{CSS}</style></head>
    <body><h1>دقة قائمة «أنت مؤهل» على سنوات الاختبار</h1>
    <p class="sub">القائمة تُبنى بمقارنة درجة الطالب بالرقم المتوقع لكل كلية. لكل عتبة: precision = نسبة ما ظهر
    في القائمة فعلاً فوق القطع المنشور، recall = نسبة الحالات المؤهلة فعلاً التي أدرجتها القائمة.
    العتبة هي الحد الأدنى الذي يسمح بتراجع صغير عن الرقم المتوقع قبل استبعاد الكلية.</p>
    {legend_html(series)}
    {svg_bars(1080, 300, labels, series, ymax=100)}
    <p class="note">precision/recall: {', '.join(f"{k.replace('score_at_', '')} {elig[k]['precision']*100:.1f}/{elig[k]['recall']*100:.1f}" for k in keys)}.
    القائمة تُبنى على الرقم المتوقع، فكل تراجع مسموح يزيد الاستدعاء ويقلّل الدقة.</p></body></html>"""
    print(render("fig6_eligibility_precision_recall", html))


if __name__ == "__main__":
    main()
