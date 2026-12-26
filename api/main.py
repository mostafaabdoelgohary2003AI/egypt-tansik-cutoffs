"""FastAPI service over the tansik warehouse: read-only JSON API + the static front end."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Iterable

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "warehouse.db"
WEB = ROOT / "web" / "out"

app = FastAPI(title="تنسيق مصر API", version="1.0.0",
              description="Published Egyptian university admission cut-offs, 2014-2026.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"],
                   allow_headers=["*"])


def db() -> sqlite3.Connection:
    if not DB.exists():
        raise HTTPException(503, "warehouse.db is missing; run etl/run_etl.py")
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def rows(sql: str, params: Iterable = ()) -> list[dict]:
    with closing(db()) as con:
        return [dict(r) for r in con.execute(sql, tuple(params)).fetchall()]


@app.get("/api/health")
def health() -> dict:
    with closing(db()) as con:
        n = con.execute("select count(*) from fact_cutoff").fetchone()[0]
        runs = con.execute("select max(run_id) from etl_run").fetchone()[0]
    return {"status": "ok", "facts": n, "last_etl_run": runs}


@app.get("/api/meta")
def meta() -> dict:
    return {
        "years": rows("select distinct year, code as system, name_ar as system_ar, total_marks "
                      "from dim_system order by year, code"),
        "streams": rows("select stream_id, code, name_ar from dim_stream order by stream_id"),
        "certificates": rows("select code, name_ar, certificate_type, sector, duration_years "
                             "from dim_certificate order by certificate_id"),
        "university_types": [r["university_type"] for r in
                             rows("select distinct university_type from dim_university order by 1")],
        "governorates": [r["governorate_ar"] for r in
                         rows("select distinct governorate_ar from dim_university "
                              "where governorate_ar is not null order by 1")],
        "families": [r["family"] for r in
                     rows("select family, count(*) c from dim_faculty group by 1 order by c desc")],
    }


@app.get("/api/faculties")
def faculties(q: str = "", limit: int = Query(30, le=200)) -> list[dict]:
    like = f"%{q}%"
    return rows("""select fa.faculty_id, fa.name_ar, fa.family, count(*) as rows
                   from dim_faculty fa join fact_cutoff f on f.faculty_id = fa.faculty_id
                   where fa.name_ar like ? group by fa.faculty_id order by rows desc limit ?""",
                (like, limit))


@app.get("/api/universities")
def universities(q: str = "", governorate: str = "", type: str = "",
                 limit: int = Query(50, le=300)) -> list[dict]:
    sql = """select u.university_id, u.name_ar, u.governorate_ar, u.university_type, count(*) as rows
             from dim_university u join fact_cutoff f on f.university_id = u.university_id
             where u.name_ar like ?"""
    params: list = [f"%{q}%"]
    if governorate:
        sql += " and u.governorate_ar = ?"
        params.append(governorate)
    if type:
        sql += " and u.university_type = ?"
        params.append(type)
    sql += " group by u.university_id order by rows desc limit ?"
    params.append(limit)
    return rows(sql, params)


@app.get("/api/cutoffs")
def cutoffs(year: int | None = None, system: str = "new", stream: str = "",
            certificate: str = "general", university: str = "", faculty: str = "",
            governorate: str = "", type: str = "", family: str = "",
            mode: str = "", limit: int = Query(200, le=2000)) -> dict:
    sql = """select f.year, sy.code as system, sy.total_marks, st.code as stream,
                    fa.name_ar as faculty, fa.family, u.name_ar as university,
                    u.governorate_ar as governorate, u.university_type,
                    f.min_score, f.min_pct, f.admission_mode, f.fee_based,
                    f.stream_evidence, f.quality_flag, src.url as source_url
             from fact_cutoff f
             join dim_system sy on sy.system_id = f.system_id
             join dim_stream st on st.stream_id = sy.stream_id
             join dim_certificate c on c.certificate_id = st.certificate_id
             join dim_faculty fa on fa.faculty_id = f.faculty_id
             join dim_university u on u.university_id = f.university_id
             join dim_source src on src.source_id = f.source_id
             where c.code = ?"""
    params: list = [certificate]
    if year is not None:
        sql += " and f.year = ?"; params.append(year)
    if system:
        sql += " and sy.code = ?"; params.append(system)
    if stream:
        sql += " and st.code = ?"; params.append(stream)
    if university:
        sql += " and u.name_ar = ?"; params.append(university)
    if faculty:
        sql += " and fa.name_ar = ?"; params.append(faculty)
    if governorate:
        sql += " and u.governorate_ar = ?"; params.append(governorate)
    if type:
        sql += " and u.university_type = ?"; params.append(type)
    if family:
        sql += " and fa.family = ?"; params.append(family)
    if mode:
        sql += " and f.admission_mode = ?"; params.append(mode)
    sql += " order by f.min_pct desc limit ?"
    params.append(limit)
    data = rows(sql, params)
    return {"count": len(data), "rows": data}


@app.get("/api/trend")
def trend(faculty: str, university: str, stream: str = "biology", certificate: str = "general",
          system: str = "new") -> dict:
    data = rows("""select f.year, sy.code as system, f.min_score, f.min_pct, sy.total_marks,
                          src.url as source_url
                   from fact_cutoff f
                   join dim_system sy on sy.system_id = f.system_id
                   join dim_stream st on st.stream_id = sy.stream_id
                   join dim_certificate c on c.certificate_id = st.certificate_id
                   join dim_faculty fa on fa.faculty_id = f.faculty_id
                   join dim_university u on u.university_id = f.university_id
                   join dim_source src on src.source_id = f.source_id
                   where fa.name_ar = ? and u.name_ar = ? and st.code = ? and c.code = ?
                     and sy.code = ?
                   order by f.year""", (faculty, university, stream, certificate, system))
    if not data:
        raise HTTPException(404, "no published cut-off for this combination")
    change = round(data[-1]["min_pct"] - data[0]["min_pct"], 2)
    return {"faculty": faculty, "university": university, "stream": stream,
            "points": data, "first_year": data[0]["year"], "last_year": data[-1]["year"],
            "change_pp": change}


@app.get("/api/compare")
def compare(faculty: str, university: str, stream: str = "biology",
            year_a: int | None = None, year_b: int | None = None,
            system: str = "new") -> dict:
    data = rows("""select f.year, f.min_score, f.min_pct, sy.total_marks
                   from fact_cutoff f
                   join dim_system sy on sy.system_id = f.system_id
                   join dim_stream st on st.stream_id = sy.stream_id
                   join dim_faculty fa on fa.faculty_id = f.faculty_id
                   join dim_university u on u.university_id = f.university_id
                   where fa.name_ar = ? and u.name_ar = ? and st.code = ? and sy.code = ?
                   order by f.year""", (faculty, university, stream, system))
    by_year = {r["year"]: r for r in data}
    if year_a is None or year_b is None:
        if len(data) < 2:
            raise HTTPException(404, "not enough years for a comparison")
        year_a, year_b = data[-2]["year"], data[-1]["year"]
    if year_a not in by_year or year_b not in by_year:
        raise HTTPException(404, "one of the years has no published cut-off")
    a, b = by_year[year_a], by_year[year_b]
    return {"faculty": faculty, "university": university, "stream": stream,
            "a": a, "b": b, "delta_pp": round(b["min_pct"] - a["min_pct"], 2)}


@app.get("/api/eligibility")
def eligibility(score: float, stream: str, year: int, system: str = "new",
                certificate: str = "general", type: str = "", governorate: str = "",
                limit: int = Query(400, le=2000)) -> dict:
    """Which faculties would take this score, read straight from the published cut-offs."""
    sql = """select fa.name_ar as faculty, fa.family, u.name_ar as university,
                    u.governorate_ar as governorate, u.university_type,
                    f.min_pct, f.min_score, f.admission_mode, src.url as source_url
             from fact_cutoff f
             join dim_system sy on sy.system_id = f.system_id
             join dim_stream st on st.stream_id = sy.stream_id
             join dim_certificate c on c.certificate_id = st.certificate_id
             join dim_faculty fa on fa.faculty_id = f.faculty_id
             join dim_university u on u.university_id = f.university_id
             join dim_source src on src.source_id = f.source_id
             where c.code = ? and f.year = ? and sy.code = ? and st.code = ?
               and f.admission_mode = 'regular'"""
    params: list = [certificate, year, system, stream]
    if type:
        sql += " and u.university_type = ?"; params.append(type)
    if governorate:
        sql += " and u.governorate_ar = ?"; params.append(governorate)
    sql += " order by f.min_pct desc"
    data = rows(sql, params)
    if not data:
        raise HTTPException(404, "no cut-offs for that year/stream")
    qualified = [r for r in data if r["min_pct"] <= score]
    above = len(data) - len(qualified)
    return {"score": score, "year": year, "stream": stream, "considered": len(data),
            "qualified": len(qualified), "not_qualified": above,
            "percentile_rank": round(100 * len(qualified) / len(data), 1),
            "rows": qualified[:limit]}


@app.get("/api/forecast")
def forecast(faculty: str, university: str, stream: str = "biology", system: str = "new") -> dict:
    """Next-year number: an extrapolation, never a published figure."""
    data = rows("""select f.year, f.min_pct from fact_cutoff f
                   join dim_system sy on sy.system_id = f.system_id
                   join dim_stream st on st.stream_id = sy.stream_id
                   join dim_faculty fa on fa.faculty_id = f.faculty_id
                   join dim_university u on u.university_id = f.university_id
                   where fa.name_ar = ? and u.name_ar = ? and st.code = ? and sy.code = ?
                   order by f.year desc limit 1""", (faculty, university, stream, system))
    if not data:
        raise HTTPException(404, "no published cut-off for this combination")
    last = data[0]
    return {"faculty": faculty, "university": university, "stream": stream,
            "last_published_year": last["year"], "last_published_pct": last["min_pct"],
            "forecast_year": last["year"] + 1, "forecast_pct": last["min_pct"],
            "error_band_pp": 2.24, "basis": "persistence: last published cut-off",
            "label": "extrapolation, not a published figure"}


@app.get("/api/quality")
def quality() -> dict:
    return {"checks": rows("""select source, rows_parsed, rows_loaded, rows_rejected, status
                              from etl_page_stat where run_id = (select max(run_id) from etl_run)
                              order by rows_rejected desc limit 10"""),
            "rejects": rows("select source, raw_name, raw_score, reason from etl_reject "
                            "where run_id = (select max(run_id) from etl_run)"),
            "run": rows("select * from etl_run order by run_id desc limit 1")}


if WEB.exists():
    app.mount("/", StaticFiles(directory=str(WEB), html=True), name="web")
else:  # during development the front end runs on its own port
    @app.get("/")
    def root() -> dict:
        return {"service": "tansik API", "docs": "/docs", "note": "front end not built yet"}
