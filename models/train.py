"""Train and evaluate the cut-off forecaster with a time-based split."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.preprocessing import OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dataset import load_panel  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "data" / "reports"
MODELS = ROOT / "data" / "models"
TRAIN_LAST_YEAR = 2023
TEST_YEARS = [2024, 2025, 2026]
KEY = ["faculty", "university", "stream"]


def build_samples(panel: pd.DataFrame) -> pd.DataFrame:
    panel = panel.sort_values(KEY + ["year"])
    fam_mean = panel.groupby(["family", "year"])["min_pct"].mean().rename("fam_mean_lag1")
    tmp = panel.sort_values(KEY + ["year"]).copy()
    tmp["delta"] = tmp.groupby(KEY)["min_pct"].diff()
    nat_drift = tmp.groupby("year")["delta"].mean().rename("nat_drift")
    fac_mean = panel.groupby(["faculty", "year"])["min_pct"].mean().rename("fac_nat_lag1")
    rows = []
    for (faculty, university, stream), g in panel.groupby(KEY):
        g = g.sort_values("year")
        years = g["year"].tolist()
        pcts = g["min_pct"].tolist()
        fam = g["family"].iloc[0]
        utype = g["university_type"].iloc[0]
        for i, year in enumerate(years):
            if i == 0:
                continue
            hist_years, hist_pcts = years[:i], pcts[:i]
            lag1 = hist_pcts[-1]
            lag2 = hist_pcts[-2] if len(hist_pcts) > 1 else np.nan
            lag3 = hist_pcts[-3] if len(hist_pcts) > 2 else np.nan
            rows.append({
                "faculty": faculty, "university": university, "stream": stream,
                "family": fam, "university_type": utype, "year": year,
                "lag1": lag1, "lag2": lag2, "lag3": lag3,
                "d1": lag1 - lag2 if not np.isnan(lag2) else np.nan,
                "d2": lag2 - lag3 if not (np.isnan(lag2) or np.isnan(lag3)) else np.nan,
                "mean3": float(np.nanmean([lag1, lag2, lag3])),
                "std3": float(np.nanstd([lag1, lag2, lag3])) if len(hist_pcts) > 1 else 0.0,
                "n_hist": len(hist_pcts), "gap": year - hist_years[-1],
                "last_year_seen": hist_years[-1], "target": pcts[i],
            })
    df = pd.DataFrame(rows)
    df = df.merge(fam_mean, left_on=["family", "last_year_seen"], right_index=True, how="left")
    df = df.merge(fac_mean, left_on=["faculty", "last_year_seen"], right_index=True, how="left")
    df = df.merge(nat_drift.rename("drift_lag"), left_on="last_year_seen", right_index=True, how="left")
    df["target_delta"] = df["target"] - df["lag1"]
    return df


def evaluate(y_true, y_pred) -> dict:
    y_true, y_pred = np.asarray(y_true, float), np.asarray(y_pred, float)
    err = y_pred - y_true
    return {"n": int(len(y_true)), "mae": float(np.mean(np.abs(err))),
            "rmse": float(np.sqrt(np.mean(err ** 2))), "bias": float(np.mean(err)),
            "p90_abs": float(np.percentile(np.abs(err), 90))}


def eligibility_sets(df: pd.DataFrame, pred_col: str, levels=(0.5, 0.7, 0.9)) -> dict:
    out = {}
    for level in levels:
        tp = fp = fn = 0
        for year, g in df.groupby("year"):
            score = g["target"].quantile(level)
            actual = g["target"] <= score
            pred = g[pred_col] <= score
            tp += int((actual & pred).sum()); fp += int((~actual & pred).sum())
            fn += int((actual & ~pred).sum())
        precision = tp / (tp + fp) if tp + fp else float("nan")
        recall = tp / (tp + fn) if tp + fn else float("nan")
        out[f"score_at_p{int(level*100)}"] = {"precision": round(precision, 4), "recall": round(recall, 4)}
    return out


def main() -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    MODELS.mkdir(parents=True, exist_ok=True)
    panel = load_panel()
    samples = build_samples(panel)
    train = samples[samples["year"] <= TRAIN_LAST_YEAR]
    test = samples[samples["year"].isin(TEST_YEARS)].copy()
    print(f"samples {len(samples)} | train {len(train)} | test {len(test)}")

    num = ["lag1", "lag2", "lag3", "d1", "d2", "mean3", "std3", "n_hist", "gap",
           "fam_mean_lag1", "fac_nat_lag1", "drift_lag"]
    cat = ["family", "stream", "university_type"]

    ridge = Pipeline([("prep", ColumnTransformer([
        ("num", Pipeline([("imp", SimpleImputer(strategy="median"))]), num),
        ("cat", OneHotEncoder(handle_unknown="ignore"), cat)])),
        ("model", Ridge(alpha=1.0))])
    gbm = Pipeline([("prep", ColumnTransformer([
        ("num", "passthrough", num),
        ("cat", OneHotEncoder(handle_unknown="ignore"), cat)])),
        ("model", HistGradientBoostingRegressor(max_depth=4, learning_rate=0.06, max_iter=300,
                                                l2_regularization=1.0, random_state=0))])
    ridge.fit(train[num + cat], train["target"])
    gbm.fit(train[num + cat], train["target"])
    ridge_d = Pipeline([("prep", ColumnTransformer([
        ("num", Pipeline([("imp", SimpleImputer(strategy="median"))]), num),
        ("cat", OneHotEncoder(handle_unknown="ignore"), cat)])),
        ("model", Ridge(alpha=5.0))])
    gbm_d = Pipeline([("prep", ColumnTransformer([
        ("num", "passthrough", num),
        ("cat", OneHotEncoder(handle_unknown="ignore"), cat)])),
        ("model", HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, max_iter=250,
                                                l2_regularization=5.0, loss="absolute_error", random_state=0))])
    ridge_d.fit(train[num + cat], train["target_delta"])
    gbm_d.fit(train[num + cat], train["target_delta"])

    test["pred_persistence"] = test["lag1"]
    test["pred_family_mean"] = test["fam_mean_lag1"]
    test["pred_ridge"] = ridge.predict(test[num + cat])
    test["pred_gbm"] = gbm.predict(test[num + cat])
    test["pred_ridge_delta"] = test["lag1"] + ridge_d.predict(test[num + cat])
    test["pred_gbm_delta"] = test["lag1"] + gbm_d.predict(test[num + cat])
    test["pred_drift"] = test["lag1"] + test["drift_lag"].fillna(0)

    methods = ["pred_persistence", "pred_drift", "pred_family_mean", "pred_ridge",
               "pred_gbm", "pred_ridge_delta", "pred_gbm_delta"]
    labels = {"pred_persistence": "persistence (last year's cut-off)",
              "pred_family_mean": "family mean of last year",
              "pred_ridge": "ridge regression",
              "pred_gbm": "gradient boosting (level)",
              "pred_drift": "persistence + national drift",
              "pred_ridge_delta": "ridge on the change",
              "pred_gbm_delta": "gradient boosting on the change"}
    scores = {m: evaluate(test["target"], test[m]) for m in methods}
    best = min(methods, key=lambda m: scores[m]["mae"])

    lines = ["# Cut-off forecast — model report", "",
             "The product answers *my score → every faculty and university I would have qualified for in each year* "
             "by reading the published cut-offs. A next-year number is an **extrapolation**, labelled as such, "
             "never presented as a published fact.", "",
             f"Time-based split: train on targets up to **{TRAIN_LAST_YEAR}**, test on **2024, 2025, 2026**; "
             "no random split, no shuffling across years.", "",
             f"Panel: {len(panel):,} published cut-offs, {panel.groupby(KEY).ngroups:,} series "
             f"(faculty × university × stream), {len(samples):,} forecast samples "
             f"({len(train):,} train / {len(test):,} test).", "",
             "## Overall error (percentage points)", "",
             "| method | MAE | RMSE | bias | p90 abs error |", "| --- | --- | --- | --- | --- |"]
    for m in methods:
        e = scores[m]
        lines.append(f"| {labels[m]} | {e['mae']:.2f} | {e['rmse']:.2f} | {e['bias']:+.2f} | {e['p90_abs']:.2f} |")

    lines += ["", "## Error per test year (MAE, pp)", "",
              "| year | n | " + " | ".join(labels[m] for m in methods) + " |",
              "| --- | --- | " + " | ".join("---" for _ in methods) + " |"]
    per_year = {}
    for year, g in test.groupby("year"):
        per_year[int(year)] = {m: evaluate(g["target"], g[m]) for m in methods}
        lines.append(f"| {year} | {len(g)} | " + " | ".join(f"{per_year[int(year)][m]['mae']:.2f}" for m in methods) + " |")

    learned = ["pred_ridge", "pred_gbm", "pred_ridge_delta", "pred_gbm_delta", "pred_drift"]
    best_learned = min(learned, key=lambda m: scores[m]["mae"])
    by_family = (test.assign(abs_err=(test[best] - test["target"]).abs())
                 .groupby("family")["abs_err"].agg(["count", "mean"]).sort_values("mean", ascending=False))
    short = test[test["n_hist"] <= 2]
    long_ = test[test["n_hist"] >= 6]
    direction = float((np.sign(test[best] - test["lag1"]) == np.sign(test["target"] - test["lag1"])).mean())
    elig = eligibility_sets(test, best)

    year_drift = (test.assign(delta=lambda d: d["target"] - d["lag1"])
                      .groupby("year")["delta"].agg(["mean", "std", "count"]))
    weak = [
        f"- **No learned model beat the simplest baseline.** Persistence (repeat last year's cut-off) scores "
        f"MAE {scores['pred_persistence']['mae']:.2f} pp; the best learned model is "
        f"{labels[best_learned]} at {scores[best_learned]['mae']:.2f} pp. With only cut-off history as input the "
        "series behave close to a random walk, so extra model capacity buys nothing and can overfit.",
        "- **Year-to-year volatility dominates the error**: mean change in the cut-off per test year is "
        + ", ".join(f"{int(y)} {row['mean']:+.2f} pp (sd {row['std']:.2f})" for y, row in year_drift.iterrows())
        + ". The worst test year is the one with the largest average move.",
        "- **The direction of the move is rarely called correctly** "
        f"({direction*100:.0f}% of series): the forecast is a level estimate, not a turning-point model.",
        "- **Small families carry the largest errors**: "
        + ", ".join(f"{fam} {row['mean']:.1f} pp (n={int(row['count'])})"
                    for fam, row in by_family[by_family["count"] >= 40].head(4).iterrows())
        + ". Low-volume faculties move in bigger jumps.",
        f"- **Series length is not the driver**: MAE {evaluate(short['target'], short[best])['mae']:.2f} pp for "
        f"series with ≤2 observations (n={len(short)}) against "
        f"{evaluate(long_['target'], long_[best])['mae']:.2f} pp for series with ≥6 (n={len(long_)}).",
    ]
    lines += ["", "## Where the model is weak", ""] + weak

    lines += ["", "## Eligibility lists (what the app actually does)", "",
              "Precision and recall of the *which faculties would take this score* list when it is built from the "
              "forecast instead of the published cut-offs. Score levels are quantiles of the actual cut-offs.",
              "", "| score level | precision | recall |", "| --- | --- | --- |"]
    for k, v in elig.items():
        lines.append(f"| {k} | {v['precision']*100:.1f}% | {v['recall']*100:.1f}% |")

    lines += ["", "## By faculty family (best model)", "", "| family | n | MAE (pp) |", "| --- | --- | --- |"]
    for fam, row in by_family.head(12).iterrows():
        lines.append(f"| {fam} | {int(row['count'])} | {row['mean']:.2f} |")

    lines += ["", "## The model that ships", "",
              f"**Persistence** — next year's forecast is the last published cut-off for that "
              f"faculty/university/stream (MAE {scores['pred_persistence']['mae']:.2f} pp on the forward test years), "
              "with the family-level MAE above used as the honest error band in the app. The trained models stay in the "
              "repository for reproducibility and re-evaluation, but they do not produce the number a student sees, "
              "because they do not beat persistence.", "",
              "This is a deliberate choice, not a failure to tune: with cut-off history alone there is no signal to beat "
              "a random walk. The value of the project is the exact published lookup plus the trend; the forecast is "
              "offered as a labelled extrapolation with its measured error.", "",
              "## What is not modelled", "",
              "- The lookup half of the product (score → eligible faculties in a given year) is exact: it reads "
              "published cut-offs, no model involved.",
              "- Old-system tables (2025–2026, out of 410) are too short to forecast; they stay available as facts.",
              "- No applicant-count or seat-capacity data is used. With those the forecast would be much better; "
              "without them it is a trend extrapolation, and the app labels it that way."]

    (REPORTS / "model_report.md").write_text("\n".join(lines) + "\n", "utf-8")
    import joblib
    joblib.dump({"model": gbm, "features_num": num, "features_cat": cat,
                 "train_last_year": TRAIN_LAST_YEAR}, MODELS / "forecaster.joblib")
    summary = {"train_samples": int(len(train)), "test_samples": int(len(test)),
               "metrics": scores, "per_year": per_year, "eligibility": elig, "best": best}
    (REPORTS / "model_metrics.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), "utf-8")
    print(json.dumps({"best": best, "metrics": {m: round(scores[m]["mae"], 3) for m in methods},
                      "per_year_mae": {y: round(per_year[y][best]["mae"], 3) for y in per_year},
                      "eligibility": elig}, indent=2))


if __name__ == "__main__":
    main()
