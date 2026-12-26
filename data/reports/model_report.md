# Cut-off forecast — model report

The product answers *my score → every faculty and university I would have qualified for in each year* by reading the published cut-offs. A next-year number is an **extrapolation**, labelled as such, never presented as a published fact.

Time-based split: train on targets up to **2023**, test on **2024, 2025, 2026**; no random split, no shuffling across years.

Panel: 27,475 published cut-offs, 3,938 series (faculty × university × stream), 23,537 forecast samples (17,234 train / 6,303 test).

## Overall error (percentage points)

| method | MAE | RMSE | bias | p90 abs error |
| --- | --- | --- | --- | --- |
| persistence (last year's cut-off) | 2.24 | 3.12 | +0.29 | 4.76 |
| persistence + national drift | 2.28 | 3.11 | +0.66 | 4.79 |
| family mean of last year | 6.44 | 8.29 | -0.21 | 12.08 |
| ridge regression | 2.56 | 3.42 | -0.97 | 5.64 |
| gradient boosting (level) | 2.53 | 3.36 | -0.13 | 5.45 |
| ridge on the change | 2.59 | 3.46 | -1.07 | 5.67 |
| gradient boosting on the change | 2.45 | 3.24 | +0.14 | 5.04 |

## Error per test year (MAE, pp)

| year | n | persistence (last year's cut-off) | persistence + national drift | family mean of last year | ridge regression | gradient boosting (level) | ridge on the change | gradient boosting on the change |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2024 | 2103 | 2.88 | 2.80 | 6.26 | 3.22 | 3.24 | 3.27 | 3.11 |
| 2025 | 2048 | 1.89 | 2.21 | 6.45 | 2.48 | 2.16 | 2.52 | 1.99 |
| 2026 | 2152 | 1.93 | 1.84 | 6.60 | 2.00 | 2.18 | 2.00 | 2.26 |

## Where the model is weak

- **No learned model beat the simplest baseline.** Persistence (repeat last year's cut-off) scores MAE 2.24 pp; the best learned model is persistence + national drift at 2.28 pp. With only cut-off history as input the series behave close to a random walk, so extra model capacity buys nothing and can overfit.
- **Year-to-year volatility dominates the error**: mean change in the cut-off per test year is 2024 +0.91 pp (sd 3.67), 2025 -0.32 pp (sd 2.58), 2026 -1.42 pp (sd 2.45). The worst test year is the one with the largest average move.
- **The direction of the move is rarely called correctly** (11% of series): the forecast is a level estimate, not a turning-point model.
- **Small families carry the largest errors**: law 3.6 pp (n=177), archaeology 3.3 pp (n=90), technology 3.0 pp (n=169), arts_design 3.0 pp (n=109). Low-volume faculties move in bigger jumps.
- **Series length is not the driver**: MAE 1.83 pp for series with ≤2 observations (n=443) against 2.19 pp for series with ≥6 (n=4771).

## Eligibility lists (what the app actually does)

Precision and recall of the *which faculties would take this score* list when it is built from the forecast instead of the published cut-offs. Score levels are quantiles of the actual cut-offs.

| score level | precision | recall |
| --- | --- | --- |
| score_at_p50 | 94.8% | 90.5% |
| score_at_p70 | 95.5% | 94.2% |
| score_at_p90 | 98.6% | 98.9% |

## By faculty family (best model)

| family | n | MAE (pp) |
| --- | --- | --- |
| law | 177 | 3.58 |
| politics | 18 | 3.58 |
| archaeology | 90 | 3.27 |
| studies | 9 | 3.25 |
| technology | 169 | 3.03 |
| arts_design | 109 | 3.02 |
| health_sciences | 8 | 2.94 |
| media | 57 | 2.94 |
| business | 261 | 2.71 |
| rehab | 18 | 2.53 |
| languages | 93 | 2.49 |
| arts | 222 | 2.48 |

## The model that ships

**Persistence** — next year's forecast is the last published cut-off for that faculty/university/stream (MAE 2.24 pp on the forward test years), with the family-level MAE above used as the honest error band in the app. The trained models stay in the repository for reproducibility and re-evaluation, but they do not produce the number a student sees, because they do not beat persistence.

This is a deliberate choice, not a failure to tune: with cut-off history alone there is no signal to beat a random walk. The value of the project is the exact published lookup plus the trend; the forecast is offered as a labelled extrapolation with its measured error.

## What is not modelled

- The lookup half of the product (score → eligible faculties in a given year) is exact: it reads published cut-offs, no model involved.
- Old-system tables (2025–2026, out of 410) are too short to forecast; they stay available as facts.
- No applicant-count or seat-capacity data is used. With those the forecast would be much better; without them it is a trend extrapolation, and the app labels it that way.
