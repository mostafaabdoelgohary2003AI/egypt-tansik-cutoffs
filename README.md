# تنسيق مصر — Egypt university admissions warehouse

An end-to-end data project on the official Egyptian university-admissions cut-offs (التنسيق): the minimum score published for every faculty and institute, by year, stream, certificate and university type.

**Status:** data, warehouse, model, API and web app are all in this repository and run from one container.
`docker build -t tansik . && docker run -p 8000:8000 tansik` serves the API and the Arabic UI on
`http://localhost:8000`.

![architecture](docs/architecture.png)

## What the data is

| source | coverage | rows collected |
| --- | --- | --- |
| `tansik.digital.gov.eg` — بيان بالحد الأدنى للقبول (general secondary) | 2014–2026, science + arts, new and old system | 24,108 published lines |
| `tansik.digital.gov.eg` — الثانوي الفني (`/Certificates/Fani/Limits/`) | 2021–2026, industrial / commercial / agricultural / tourism, 3 and 5 years | 4,685 published lines |
| Ministry announcement — الجامعات الخاصة والأهلية | 2025, 2026, percentages per faculty group | 17 published values |
| دليل القبول 2026 — الكليات والمعاهد المتاحة | 2026 | used as the stream-eligibility rule, not as facts |

Every figure is read from the page quoted in `dim_source.url`, and the raw text of all 78 pages is kept under `data/raw/` with its SHA-256 so the warehouse can be rebuilt offline.

## Warehouse design: a starflake, not a pure star

`dim_university`, `dim_year` and `dim_faculty` stay denormalised, exactly as in a star schema. Only the certificate branch is normalised:

```
dim_certificate ──▶ dim_stream ──▶ dim_system
   (general /        (biology,        (new / old system
    technical)        math, arts,      + total marks for
                      unspecified,     that year)
                      technical)
```

The reason: that branch is the one real hierarchy in the data. A certificate has streams, a stream runs under a system, and the system is what carries the total marks used to turn a score into a percentage — 410 for 2014–2024 and for the old-system 2025–2026 tables, 320 for the new system. Flattening it into the fact table would repeat total marks on every row and leave "percentage of total" ambiguous. Governorate stays an attribute on `dim_university` rather than a dimension of its own: it is a property of the university, not an independent axis, and splitting it would add a join with no analytical gain.

| table | rows | what it holds |
| --- | --- | --- |
| `fact_cutoff` | 39,813 | published minimum score, percentage, admission mode (regular / انتساب موجه), fee flag, stream evidence, quality flag |
| `dim_year` | 13 | 2014–2026 |
| `dim_certificate` | 9 | general + 8 technical certificates, with sector and duration (3 or 5 years) |
| `dim_stream` | 12 | علوم / رياضة / أدبي / غير محدد / فني, per certificate |
| `dim_system` | 93 | stream × year × system, carrying `total_marks` |
| `dim_faculty` | 1,132 | programme name and family (medicine, engineering, computing, …) |
| `dim_university` | 591 | institution, governorate, type: حكومي / أهلي / خاص / تكنولوجي / معهد |
| `dim_source` | 80 | official URL, page title, fetch time, SHA-256 |
| `etl_run`, `etl_reject`, `etl_page_stat` | — | run log, rejected rows with reasons, per-page statistics |

## ETL

```bash
python3 etl/extract.py --refresh     # re-download the raw pages (optional)
python3 etl/run_etl.py               # extract → transform → load
python3 etl/qc.py                    # data-quality checks, non-zero exit on failure
```

* **Extract** keeps the raw text of every page plus its hash; without `--refresh` it reuses what is on disk, so the pipeline runs offline.
* **Transform** normalises Arabic (hamza/alef, ة/ه, ى/ي, spacing), splits programme from university with a curated alias table, maps the governorate, derives the faculty family, resolves the stream, and converts each score to a percentage of that year's total.
* **Load** upserts on a natural key `(source_id, row_no, system_id)`. Running it twice inserts nothing and updates everything: verified — run 2 reported `inserted 0, updated 39,813`, and the fact count stayed 39,813.
* Every run writes `data/reports/data_quality.md` with rows in, rows loaded, rows rejected, per-page statistics and the check results.

### Stream assignment, and what is deliberately not inferred

For each faculty the ministry publishes up to three pools: the أدبي minimum on the arts page, and on the science page either one science minimum or two rows (one labelled علوم, one رياضة). The warehouse records how each fact got its stream in `stream_evidence`:

| evidence | facts | meaning |
| --- | --- | --- |
| `published_single_minimum` | 21,670 | one published science minimum for a faculty that takes both science sub-streams; loaded once per stream, same value, flagged |
| `arts_page` | 8,391 | the arts statement, no sub-streams |
| `technical_certificate` | 4,681 | technical secondary, the stream is the certificate sector |
| `explicit_label` | 1,897 | the page itself labels the row علوم or رياضة |
| `rule_single_stream` | 1,907 | single row for a faculty the official guide assigns to one stream only (medicine family → علوم, engineering → رياضة) |
| `complement_of_math_row` | 1,078 | a sibling row is labelled رياضة, so the unlabelled row is the علوم pool |
| `published_for_all_streams` | 189 | private/national table published as one percentage per faculty |

No ordering rule, no interpolation, no guessing: where the ministry does not publish which sub-stream a number belongs to, the row is not invented. (After cleaning, no rows remained in that state; the earlier draft had 246 of them.)

## The forecast, and what it is worth

`models/train.py` compares a persistence baseline against ridge and gradient-boosting models, in two framings: predicting the level, and predicting the year-over-year change. Validation is forward in time only — **train on targets up to 2023, test on 2024, 2025 and 2026** — because a random split would leak future years into the training set.

| method | MAE (pp) | RMSE | bias |
| --- | --- | --- | --- |
| **persistence (last published cut-off)** | **2.24** | 3.12 | +0.29 |
| persistence + national drift | 2.28 | 3.11 | +0.66 |
| gradient boosting on the change | 2.45 | 3.24 | +0.14 |
| gradient boosting (level) | 2.53 | 3.36 | -0.13 |
| ridge regression | 2.56 | 3.42 | -0.97 |
| ridge on the change | 2.59 | 3.46 | -1.07 |
| family mean of last year | 6.44 | 8.29 | -0.21 |

**No learned model beat the simplest baseline**, so persistence is what ships: the forecast for next year is the last published cut-off, with the family-level MAE as its error band and an explicit `extrapolation` label. That is the honest result — with cut-off history alone the series behave close to a random walk, and a model that pretends otherwise would mislead a student. Full detail, including the weakest families and the direction-of-change accuracy, is in `data/reports/model_report.md`.

The other half of the product needs no model at all: *my score → every faculty and university I would have qualified for in a given year* is an exact lookup over the published cut-offs.

```bash
python3 models/train.py        # trains, evaluates, writes data/reports/model_report.md
python3 models/forecast.py     # writes data/forecasts_2027.csv (labelled extrapolation)
```

## The app

`api/main.py` is a FastAPI service over the warehouse (read-only SQLite, 10 endpoints), and `web/` is a
Next.js static export in Arabic (RTL) that the API serves from the same origin, so there is one container
and no CORS in production.

What it does:

| control | what it answers |
| --- | --- |
| مجموعك (%) + الشعبة + السنة | every faculty/university that score would have qualified for in that year, read straight from the published cut-offs |
| filters: نوع الجامعة / المحافظة | government, national (أهلي), private (خاص), technological (تكنولوجي) and institutes are filtered, never pooled |
| click any row | the full published trend for that faculty/university across the 13 years, a two-year comparison, and next year's extrapolation with its error band and an explicit «استقراء» label |
| نسخ / تصدير PDF | copy the result as text, or print to PDF |

```bash
python3 etl/run_etl.py                       # build data/warehouse.db
cd web && npm ci && npm run build            # writes web/out (static export)
python3 -m uvicorn api.main:app --port 8000  # API + UI on :8000
```

### Evaluation figures

Each figure is a separate PNG in `docs/figures/`, regenerated by `python3 models/figures.py`:

| figure | what it shows |
| --- | --- |
| `fig1_model_comparison` | the six methods against persistence: MAE, RMSE, bias, error at the 90th percentile |
| `fig2_series_persistence_forecast` | one faculty's published line across 13 years, what persistence would have predicted each year, and the next-year extrapolation with its band |
| `fig3_residuals` | residual distribution for persistence and for gradient boosting |
| `fig4_error_by_year` | MAE per test year per method |
| `fig5_error_by_family` | MAE per faculty family (law 3.58 worst, tourism 0.61 best) |
| `fig6_eligibility_precision_recall` | precision and recall of the «أنت مؤهل» list at p50/p70/p90 |

## Data-quality results

All checks pass:

```
[ok] score and percentage agree (max diff)          0.01
[ok] percentages within 0-100                          0
[ok] no score above the year total                     0
[ok] no duplicate rows for one published line           0
[ok] same faculty/university/stream with one value      0
[ok] every row carries its source URL                   0
[ok] institutions matched to a type                     0
```

4 rows were rejected out of 28,856 published lines, all `percentage_out_of_range`: two rows print `0.000` for كليات الحقوق at كفر الشيخ in the 2021 commercial table, and two are placeholder rows reading «لا توجد كلية».

Facts by university type: حكومي 24,399 · معهد 11,589 · تكنولوجي 3,636 · أهلي 162 · خاص 27. Types are never pooled in the same comparison.

## Known limitations

1. **No official governorate-level cut-off exists.** The ministry publishes one minimum per faculty/university; governorate is the location of that university, and a student's home governorate only matters through the geographic rules (تقليل الاغتراب).
2. **Private and national universities** publish minimum *percentages* per faculty group across university groups, not per named university; those facts carry `quality_flag = group_level_source`.
3. **Equivalent certificates** (الشهادات المعادلة) have their own section on the portal and are not collected yet.
4. Technical secondary tables exist only from 2021; earlier years return 404 on the portal.
5. Programme names are free text and drift between years; the split into programme + university uses a curated alias table (46 university aliases, 117 city tokens), so a small residue of institute names stays as its own institution.

## Repository layout

```
etl/          extract.py · transform.py · load.py · run_etl.py · qc.py · schema.sql · reference.py
models/       dataset.py · train.py · forecast.py
data/raw/     78 raw statement pages + manifest.json (URL, hash)
data/reports/ data_quality.md (written by every run)
data/warehouse.db  built artifact (rebuild with etl/run_etl.py), not committed
data/forecasts_2027.csv  next-year extrapolation, labelled as such
api/          main.py (FastAPI: /api/meta, /cutoffs, /trend, /compare, /eligibility, /forecast, /quality)
web/          Next.js app (Arabic RTL), static export to web/out, served by the API
docs/         architecture.png + architecture.html, figures/ (6 evaluation PNGs)
Dockerfile    node stage builds the front end, python stage builds the warehouse and serves both
```
