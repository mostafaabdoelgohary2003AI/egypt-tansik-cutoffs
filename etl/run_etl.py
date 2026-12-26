"""Run the full ETL: extract -> transform -> load, and write the quality report."""
from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract  # noqa: E402
import load as loader  # noqa: E402
import transform  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "data" / "reports"


def main(refresh: bool = False) -> dict:
    REPORTS.mkdir(parents=True, exist_ok=True)
    print("== extract")
    stats = extract.collect(refresh=refresh)
    jobs = stats["jobs"]
    general_jobs = [j for j in jobs if j["kind"] == "general"]
    technical_jobs = [j for j in jobs if j["kind"] == "technical"]
    print(f"   {stats['total']} pages | fetched {stats['fetched']} | reused {stats['skipped']} "
          f"| failed {stats['failed']}")

    print("== transform")
    records, rejects = transform.build(general_jobs, technical_jobs)
    print(f"   {len(records)} records | {len(rejects)} rejected")

    print("== load")
    manifest = json.loads((ROOT / "data" / "raw" / "manifest.json").read_text("utf-8"))
    sources_meta = {}
    for job in jobs:
        meta = dict(manifest.get(job["name"], {}))
        meta.setdefault("url", job["url"])
        meta["certificate"] = job.get("certificate", "general")
        sources_meta[job["name"]] = meta
    for year in (2025, 2026):
        sources_meta[f"private_{year}"] = {
            "url": "https://www.almasryalyoum.com/news/details/" +
                   ("3519421" if year == 2025 else "4339084"),
            "title_ar": f"الحدود الدنيا للقبول بالجامعات الخاصة والأهلية {year}",
            "certificate": "general",
        }
    result = loader.load(records, rejects, sources_meta)
    print(f"   run {result['run_id']}: inserted {result['loaded']}, updated {result['updated']}, "
          f"rejected {result['rejected']}, pages {result['pages']}")

    report = build_report(records, rejects, result, stats)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    (REPORTS / f"etl_run_{stamp}.md").write_text(report, "utf-8")
    (REPORTS / "data_quality.md").write_text(report, "utf-8")
    print(f"   report -> data/reports/data_quality.md")
    return result


def build_report(records, rejects, result, stats) -> str:
    by_cert = Counter(r["certificate"] for r in records)
    by_stream = Counter(r["stream"] for r in records)
    by_type = Counter(r["university_type"] for r in records)
    by_evidence = Counter(r["stream_evidence"] for r in records)
    by_year = Counter((r["year"], r["system"]) for r in records)
    reason = Counter(r["reason"] for r in rejects)
    flags = Counter(r["quality_flag"] for r in records if r["quality_flag"])
    lines = [
        "# ETL run report", "",
        f"- run id: {result['run_id']}",
        f"- started: {result['started']}  finished: {result['finished']}",
        f"- pages: {stats['total']} (fetched {stats['fetched']}, reused {stats['skipped']}, failed {stats['failed']})",
        f"- records in: {len(records) + len(rejects)}",
        f"- rows loaded: {result['loaded']} inserted, {result['updated']} updated (idempotent upsert)",
        f"- rows rejected: {result['rejected']}",
        "", "## Rows per certificate", "", "| certificate | rows |", "| --- | --- |",
    ]
    lines += [f"| {k} | {v} |" for k, v in sorted(by_cert.items())]
    lines += ["", "## Rows per stream", "", "| stream | rows |", "| --- | --- |"]
    lines += [f"| {k} | {v} |" for k, v in sorted(by_stream.items())]
    lines += ["", "## Rows per university type", "", "| type | rows |", "| --- | --- |"]
    lines += [f"| {k} | {v} |" for k, v in sorted(by_type.items())]
    lines += ["", "## Stream evidence", "", "| evidence | rows |", "| --- | --- |"]
    lines += [f"| {k} | {v} |" for k, v in sorted(by_evidence.items())]
    lines += ["", "## Rows per year and system", "", "| year | system | rows |", "| --- | --- | --- |"]
    lines += [f"| {y} | {s} | {n} |" for (y, s), n in sorted(by_year.items())]
    lines += ["", "## Rejected rows", "", "| reason | rows |", "| --- | --- |"]
    lines += [f"| {k} | {v} |" for k, v in sorted(reason.items())] or ["| none | 0 |"]
    lines += ["", "## Quality flags on loaded rows", "", "| flag | rows |", "| --- | --- |"]
    lines += [f"| {k} | {v} |" for k, v in sorted(flags.items())] or ["| none | 0 |"]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main(refresh="--refresh" in sys.argv)
