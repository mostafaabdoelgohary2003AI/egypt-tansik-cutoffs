"""Build the modelling panel from the warehouse.

One series = (faculty, university, stream) for the general secondary certificate,
regular admission only. Duplicate published lines for the same series and year
are averaged (they are the two entries printed for a technological college).
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "warehouse.db"


def load_panel(include_old_system: bool = False) -> pd.DataFrame:
    con = sqlite3.connect(DB)
    q = """
        SELECT year, system, certificate, stream, faculty, faculty_family AS family,
               university, governorate, university_type, min_score, min_pct, admission_mode
        FROM v_cutoff
        WHERE certificate = 'general' AND admission_mode = 'regular'
    """
    df = pd.read_sql(q, con)
    con.close()
    if not include_old_system:
        df = df[df["system"] == "new"]
    df = (df.groupby(["faculty", "university", "stream", "system", "year"], as_index=False)
            .agg(min_pct=("min_pct", "mean"), min_score=("min_score", "mean"),
                 family=("family", "first"), governorate=("governorate", "first"),
                 university_type=("university_type", "first")))
    return df.sort_values(["faculty", "university", "stream", "year"]).reset_index(drop=True)


def series_summary(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby(["faculty", "university", "stream"]).agg(
        first_year=("year", "min"), last_year=("year", "max"),
        n_years=("year", "nunique"), mean_pct=("min_pct", "mean"),
        family=("family", "first"), university_type=("university_type", "first"))
    return g.reset_index()


if __name__ == "__main__":
    panel = load_panel()
    print(panel.shape)
    s = series_summary(panel)
    print("series:", len(s))
    print(s["n_years"].value_counts().sort_index().to_string())
    print(s["family"].value_counts().head(10).to_string())
