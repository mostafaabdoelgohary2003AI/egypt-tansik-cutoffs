"""Load step: idempotent upsert into the starflake warehouse (SQLite)."""
from __future__ import annotations

import sqlite3
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reference as R  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "warehouse.db"
SCHEMA = Path(__file__).resolve().parent / "schema.sql"

# stream members per certificate family
GENERAL_STREAMS = [
    ("biology", R.STREAM_NAMES["biology"]),
    ("math", R.STREAM_NAMES["math"]),
    ("arts", R.STREAM_NAMES["arts"]),
    ("unspecified", R.STREAM_NAMES["unspecified"]),
]
TECHNICAL_STREAMS = [("technical", "ثانوي فني")]


def connect():
    conn = sqlite3.connect(DB)
    conn.executescript(SCHEMA.read_text("utf-8"))
    return conn


def _id(conn, table, id_col, where: dict):
    clause = " AND ".join(f"{k} = ?" for k in where)
    row = conn.execute(f"SELECT {id_col} FROM {table} WHERE {clause}", tuple(where.values())).fetchone()
    return row[0] if row else None


def _get_or_create(conn, table, id_col, where: dict, extra: dict):
    existing = _id(conn, table, id_col, where)
    if existing:
        return existing
    cols = list(where) + list(extra)
    vals = list(where.values()) + list(extra.values())
    cur = conn.execute(
        f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", vals)
    return cur.lastrowid


def load(records, rejects, sources_meta):
    conn = connect()
    started = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    run_id = conn.execute(
        "INSERT INTO etl_run (started_at, status) VALUES (?, 'running')", (started,)).lastrowid

    # ---- dimensions -------------------------------------------------------
    for year in sorted({r["year"] for r in records}):
        conn.execute("INSERT OR IGNORE INTO dim_year (year) VALUES (?)", (year,))

    cert_ids = {}
    for code, name_ar, name_en, ctype, sector, years in R.CERTIFICATES:
        conn.execute(
            """INSERT INTO dim_certificate (code, name_ar, name_en, certificate_type, sector, duration_years)
               VALUES (?,?,?,?,?,?)
               ON CONFLICT(code) DO UPDATE SET name_ar=excluded.name_ar, name_en=excluded.name_en,
                 certificate_type=excluded.certificate_type, sector=excluded.sector,
                 duration_years=excluded.duration_years""",
            (code, name_ar, name_en, ctype, sector, years))
        cert_ids[code] = _id(conn, "dim_certificate", "certificate_id", {"code": code})

    stream_ids = {}
    for cert_code, streams in (("general", GENERAL_STREAMS), *[(c[0], TECHNICAL_STREAMS) for c in R.CERTIFICATES if c[3] == "technical"]):
        for code, name_ar in streams:
            stream_ids[(cert_code, code)] = _get_or_create(
                conn, "dim_stream", "stream_id",
                {"certificate_id": cert_ids[cert_code], "code": code},
                {"name_ar": name_ar})

    system_ids = {}
    for rec in records:
        key = (rec["certificate"], rec["stream"], rec["year"], rec["system"])
        if key in system_ids:
            continue
        total = (R.TOTAL_MARKS_OLD_SYSTEM if rec["system"] == "old" else R.TOTAL_MARKS).get(rec["year"])
        sid = stream_ids[(rec["certificate"], rec["stream"])]
        system_ids[key] = _get_or_create(
            conn, "dim_system", "system_id",
            {"stream_id": sid, "year": rec["year"], "code": rec["system"]},
            {"name_ar": "نظام قديم" if rec["system"] == "old" else "نظام حديث",
             "total_marks": total})

    src_ids = {}
    for name in sorted({r["source"] for r in records}):
        meta = sources_meta.get(name, {})
        conn.execute(
            """INSERT INTO dim_source (page_file, url, title_ar, certificate, fetched_at, sha256, numeric_rows)
               VALUES (?,?,?,?,?,?,?)
               ON CONFLICT(page_file) DO UPDATE SET url=excluded.url, title_ar=excluded.title_ar,
                 certificate=excluded.certificate, fetched_at=excluded.fetched_at,
                 sha256=excluded.sha256, numeric_rows=excluded.numeric_rows""",
            (name, meta.get("url", ""), meta.get("title_ar", ""),
             meta.get("certificate", "general"), meta.get("fetched_at", ""),
             meta.get("sha256", ""), meta.get("numeric_rows")))
        src_ids[name] = _id(conn, "dim_source", "source_id", {"page_file": name})

    fac_ids, uni_ids = {}, {}
    loaded = updated = 0
    page_counts = Counter()
    page_rejected = Counter(r["source"] for r in rejects)

    for rec in records:
        if rec["faculty"] not in fac_ids:
            fac_ids[rec["faculty"]] = _get_or_create(
                conn, "dim_faculty", "faculty_id", {"name_ar": rec["faculty"]},
                {"family": rec["family"]})
        uni = rec["university"] or "غير محدد"
        if uni not in uni_ids:
            uni_ids[uni] = _get_or_create(
                conn, "dim_university", "university_id", {"name_ar": uni},
                {"governorate_ar": rec["governorate"] or None,
                 "university_type": rec["university_type"]})
        sys_id = system_ids[(rec["certificate"], rec["stream"], rec["year"], rec["system"])]
        sid = src_ids[rec["source"]]
        exists = conn.execute(
            "SELECT fact_id FROM fact_cutoff WHERE source_id=? AND row_no=? AND system_id=?",
            (sid, rec["row_no"], sys_id)).fetchone()
        conn.execute(
            """INSERT INTO fact_cutoff (year, system_id, faculty_id, university_id, source_id,
                    row_no, min_score, min_pct, admission_mode, fee_based, stream_evidence, quality_flag)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(source_id, row_no, system_id) DO UPDATE SET
                 year=excluded.year, faculty_id=excluded.faculty_id,
                 university_id=excluded.university_id, min_score=excluded.min_score,
                 min_pct=excluded.min_pct, admission_mode=excluded.admission_mode,
                 fee_based=excluded.fee_based, stream_evidence=excluded.stream_evidence,
                 quality_flag=excluded.quality_flag""",
            (rec["year"], sys_id, fac_ids[rec["faculty"]], uni_ids[uni], sid, rec["row_no"],
             rec["min_score"], rec["min_pct"], rec["admission_mode"], rec["fee_based"],
             rec["stream_evidence"], rec["quality_flag"]))
        if exists:
            updated += 1
        else:
            loaded += 1
        page_counts[rec["source"]] += 1

    for rej in rejects:
        conn.execute(
            """INSERT INTO etl_reject (run_id, source, row_no, raw_name, raw_score, reason)
               VALUES (?,?,?,?,?,?)""",
            (run_id, rej["source"], rej["row_no"], rej["raw_name"], rej["raw_score"], rej["reason"]))

    for src, n in page_counts.items():
        rej = page_rejected.get(src, 0)
        conn.execute(
            """INSERT INTO etl_page_stat (run_id, source, rows_parsed, rows_loaded, rows_rejected, status)
               VALUES (?,?,?,?,?,?) ON CONFLICT(run_id, source) DO UPDATE SET
                 rows_parsed=excluded.rows_parsed, rows_loaded=excluded.rows_loaded,
                 rows_rejected=excluded.rows_rejected, status=excluded.status""",
            (run_id, src, n + rej, n, rej, "ok" if rej == 0 else "partial"))

    finished = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    conn.execute(
        """UPDATE etl_run SET finished_at=?, status='success', pages=?, rows_extracted=?,
             rows_loaded=?, rows_rejected=?, rows_updated=? WHERE run_id=?""",
        (finished, len(page_counts), len(records) + len(rejects), loaded, len(rejects),
         updated, run_id))
    conn.commit()
    return {"run_id": run_id, "loaded": loaded, "updated": updated, "rejected": len(rejects),
            "pages": len(page_counts), "started": started, "finished": finished}
