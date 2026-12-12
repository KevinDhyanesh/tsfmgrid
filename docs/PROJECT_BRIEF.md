# Project brief

## Goal
IEEE conference paper (6 pages) in ~4 weeks:
"How Wrong Could Tomorrow's Forecast Be? Calibrated Uncertainty Bands for U.S. Grid
Operators' Day-Ahead Load Forecasts Using Zero-Shot Foundation Models and Adaptive
Conformal Prediction."

## The idea
- Every U.S. balancing authority (BA) publishes a day-ahead demand forecast (one number
  per hour, no range). EIA-930 BALANCE files contain it next to actual demand.
- We add a calibrated 80% / 90% range around forecasts and test whether it holds,
  especially during extreme-demand weeks.
- Forecast sources compared:
  1. Official BA forecast
  2. Chronos-Bolt forecasting demand directly (job A)
  3. Hybrid = official forecast + Chronos forecast of the official forecast's *error* (job B)
  4. Seasonal-naive (same hour last week)
- Interval methods on top of each source:
  - M0 raw model quantiles (Chronos only)
  - M1 split conformal (fixed calibration window)
  - M2 ACI (Gibbs & Candes 2021)
  - M3 Reset-ACI (ours): ACI + CUSUM shift detector; on alarm, keep only recent
    scores and use a larger step size for 48 h.

## Framing after the first results (2026-12-11, decided by KEV)
Reset-ACI (M3) did not beat ACI (M2) on worst-week coverage in 2025 (33 wins, 53 losses), and a
bounded local-ACI variant (M4) was dominated on 2024 (results/variant_check_2024.md). The paper's
headline is now (1) the zero-shot hybrid: Chronos forecasting the official forecast's error cuts
2025 MAPE from 2.88% to 2.29% (the full evaluation later showed its calibrated bands are not
significantly narrower, see docs/RESULTS.md), and (2) the finding that every calibration method
holds on average but drops to about 52-55% coverage (80% target) in the worst week. M3 stays in
the comparison as a reported negative result.

## Rules
- No data leakage: test period = 2025-01-01 onward. Chronos-Bolt was trained on the UCI
  Electricity dataset, never on EIA-930 2025+ data. 2024 = validation (tune thresholds there only).
- The official forecast for day D is known on day D-1, so using it for day D is allowed.
- Known data issue: CAISO (CISO) demand hour labels are shifted by one hour vs its forecast
  since 2022-06-14. Fix or drop. Log every correction in results/data_corrections.md.
- Scope: 15 largest clean BAs. Chronos-Bolt small and base only.

## Metrics
Coverage (overall, normal weeks, extreme weeks), worst-week coverage, mean width,
reserve shortfall MW (sum of max(0, y - upper)), MASE, Wilcoxon test across BAs.

## Pipeline
python src/download.py        # EIA-930 BALANCE CSVs -> data/raw
python src/clean.py           # -> data/clean/<BA>.parquet
python src/forecast.py        # Chronos jobs A and B -> results/forecasts_<BA>.parquet
python src/evaluate.py        # intervals + metrics -> results/metrics.csv
