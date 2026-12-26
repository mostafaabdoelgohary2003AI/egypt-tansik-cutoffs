"""Extract step: fetch the official statement pages and keep the raw text.

Every page is stored as data/raw/<name>.md with a two-line header carrying the
source URL and the fetch time, plus data/raw/manifest.json with the sha256 of
each payload. Re-running with --refresh re-downloads; without it, existing raw
files are reused so the pipeline runs offline.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reference as R  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
MANIFEST = RAW / "manifest.json"
UA = "Mozilla/5.0 (compatible; tansik-etl/1.0; +https://github.com/)"


def _fetch(url: str, retries: int = 3) -> str:
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read()
            # the portal serves Arabic pages as UTF-8; fall back to windows-1256
            try:
                return raw.decode("utf-8")
            except UnicodeDecodeError:
                return raw.decode("windows-1256", errors="replace")
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"fetch failed for {url}: {last}")


def html_to_text(html: str) -> str:
    """Turn a statement page into a pipe table of (faculty, value) rows."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    heading = ""
    for node in soup.find_all(string=True):
        text = str(node).strip()
        if "الحد الأدني" in text or "الحد الأدنى" in text:
            heading = re.sub(r"\s+", " ", text)
            break
    lines = []
    for table in soup.find_all("table"):
        for tr in table.find_all("tr"):
            cells = [re.sub(r"\s+", " ", td.get_text(" ", strip=True)) for td in tr.find_all("td")]
            if len(cells) < 2 or not cells[0]:
                continue
            lines.append("| " + " | ".join(cells[:2]) + " |")
    if not lines:
        text = soup.get_text("\n", strip=True)
        lines = [ln for ln in text.split("\n") if ln.strip()]
    return heading + "\n\n" + "\n".join(lines)


def page_name(kind: str, **kw) -> str:
    if kind == "general":
        return f"Limit{kw['stream']}{kw['year']}"
    if kind == "technical":
        return f"Fani{kw['year']}_{kw['page']}"
    return kind


def collect(refresh: bool = False, only: str | None = None) -> dict:
    RAW.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text("utf-8")) if MANIFEST.exists() else {}
    jobs = []

    if only in (None, "general"):
        for year in R.GENERAL_YEARS:
            for stream in ("E", "A"):
                jobs.append({
                    "name": page_name("general", stream=stream, year=year),
                    "url": R.PAGE_URL.format(stream=stream, year=year),
                    "kind": "general", "year": year, "stream": stream,
                })
            for stream in ("Eo", "Ao"):
                if year in R.OLD_SYSTEM_YEARS:
                    jobs.append({
                        "name": page_name("general", stream=stream, year=year),
                        "url": R.PAGE_URL.format(stream=stream, year=year),
                        "kind": "general", "year": year, "stream": stream,
                    })

    if only in (None, "technical"):
        for year in R.TECHNICAL_YEARS:
            for page, cert in R.TECHNICAL_PAGES.items():
                jobs.append({
                    "name": page_name("technical", year=year, page=page),
                    "url": R.TECHNICAL_URL.format(year=year, page=page),
                    "kind": "technical", "year": year, "page": page, "certificate": cert,
                })

    fetched = skipped = failed = 0
    for job in jobs:
        path = RAW / f"{job['name']}.md"
        if path.exists() and not refresh:
            skipped += 1
            job["path"] = str(path.relative_to(ROOT))
            job.setdefault("sha256", manifest.get(job["name"], {}).get("sha256"))
            continue
        try:
            body = html_to_text(_fetch(job["url"]))
        except Exception as exc:  # noqa: BLE001
            print(f"  ! {job['name']}: {exc}")
            failed += 1
            continue
        fetched_at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        payload = f"source_url: {job['url']}\nfetched_at: {fetched_at}\n\n{body}"
        path.write_text(payload, "utf-8")
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        manifest[job["name"]] = {
            "url": job["url"], "fetched_at": fetched_at, "sha256": digest,
            "kind": job["kind"], **{k: v for k, v in job.items() if k not in ("url", "name", "kind")},
        }
        job.update(path=str(path.relative_to(ROOT)), sha256=digest)
        fetched += 1

    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), "utf-8")
    return {"jobs": jobs, "fetched": fetched, "skipped": skipped, "failed": failed,
            "total": len(jobs)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--only", choices=["general", "technical"])
    args = ap.parse_args()
    stats = collect(refresh=args.refresh, only=args.only)
    print(f"extract: {stats['total']} pages, fetched {stats['fetched']}, "
          f"reused {stats['skipped']}, failed {stats['failed']}")
