"""Produce the next-year extrapolation table the app will serve."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataset import load_panel  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TARGET_YEAR = 2027
KEY = ["faculty", "university", "stream"]


def main() -> None:
    metrics = json.loads((ROOT / "data" / "reports" / "model_metrics.json").read_text("utf-8"))
    report = (ROOT / "data" / "reports" / "model_report.md").read_text("utf-8")
    band = {}
    for line in report.splitlines():
        if line.startswith("| ") and line.count("|") == 4 and "family" not in line and "---" not in line:
            parts = [p.strip() for p in line.strip("|").split("|")]
            try:
                band[parts[0]] = float(parts[2])
            except (ValueError, IndexError):
                continue

    panel = load_panel()
    last = panel.sort_values("year").groupby(KEY, as_index=False).last()
    last = last[last["year"] >= TARGET_YEAR - 3]
    out = pd.DataFrame({
        "faculty": last["faculty"], "university": last["university"], "stream": last["stream"],
        "faculty_family": last["family"], "university_type": last["university_type"],
        "governorate": last["governorate"],
        "last_published_year": last["year"], "last_published_pct": last["min_pct"],
        "forecast_year": TARGET_YEAR, "forecast_pct": last["min_pct"].round(2),
        "error_band_pp": last["family"].map(band).fillna(
            metrics["metrics"]["pred_persistence"]["mae"]).round(2),
        "basis": "persistence: last published cut-off",
        "label": "extrapolation, not a published figure",
    }).sort_values(["faculty", "university", "stream"])
    path = ROOT / "data" / "forecasts_2027.csv"
    out.to_csv(path, index=False, encoding="utf-8")
    print(f"wrote {path} rows={len(out)}")
    print(out.head(4).to_string(index=False))


if __name__ == "__main__":
    main()
