# Calibrated uncertainty bands for U.S. grid operators' day-ahead load forecasts

[![tests](https://github.com/KevinDhyanesh/tsfmgrid/actions/workflows/ci.yml/badge.svg)](https://github.com/KevinDhyanesh/tsfmgrid/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Zero-shot Chronos-Bolt + adaptive conformal prediction on EIA-930 data.
See [docs/PROJECT_BRIEF.md](docs/PROJECT_BRIEF.md) for the full project brief.

## Status (December 2026)
- Data: EIA-930 BALANCE files 2019-2025, cleaned for 15 balancing authorities
  (PJM, MISO, ERCO, SOCO, TVA, NYIS, FPL, ISNE, DUK, CPLE, BPAT, PACE, SCEG, AECI, TEC).
- Forecast sources: official BA day-ahead forecast, seasonal naive, Chronos-Bolt (small and base)
  on demand (A), hybrid official + Chronos forecast of the official error (B), and a from-scratch
  LightGBM baseline.
- Interval methods: raw Chronos quantiles (M0), split conformal (M1), ACI (M2), Reset-ACI (M3).
- Findings on the 2025 test year: see [docs/RESULTS.md](docs/RESULTS.md). In short, the hybrid
  cuts point error by about a fifth, but its calibrated bands are not reliably narrower; ACI fixes
  coverage in peak-demand weeks but the worst week still falls to about 55% (80% target); Reset-ACI
  is no better than ACI.
- Full metrics, tests and figures: `results/metrics_*.csv`, `results/tests_*.csv`,
  `results/figures/`, `results/table_main.tex`.
- Still to do: the paper.

## Results (2025 test year)

15 balancing authorities, forecasts issued at 12:00 UTC the day before, Chronos-Bolt small (bolt-base agrees, see `results/*_chronos-bolt-base.csv`). Reset-ACI tuned on 2024 only. *Extreme weeks* = each region's 5 highest-peak-demand weeks of 2025. Tests are paired Wilcoxon signed-rank tests across the 15 regions. Plain-language summary: [docs/RESULTS.md](docs/RESULTS.md).

### Point forecast accuracy (mean of 15 regions)

| Source | MAPE % | MASE | MAE (MW) | MAE in extreme weeks (MW) | MAPE % (bolt-base) |
|---|---|---|---|---|---|
| Hybrid (official + Chronos on its error) | 2.29 | 0.255 | 450 | 555 | 2.31 |
| Official BA forecast | 2.88 | 0.325 | 597 | 772 | 2.88 |
| Chronos-Bolt on demand | 6.46 | 0.679 | 1,338 | 1,833 | 6.44 |
| LightGBM (from scratch) | 6.75 | 0.725 | 1,461 | 2,117 | 6.75 |
| Seasonal naive | 10.76 | 1.131 | 2,271 | 3,095 | 10.76 |

![MASE per region](results/figures/fig1_mase.png)

### MAPE % by region

| Region | Hybrid | Official | Chronos | LightGBM | Naive |
|---|---|---|---|---|---|
| SOCO | **0.39** | 1.22 | 6.49 | 6.67 | 11.37 |
| AECI | 1.59 | **1.55** | 10.40 | 10.98 | 18.36 |
| BPAT | **1.96** | 2.01 | 3.32 | 3.60 | 5.64 |
| TVA | **2.18** | 2.31 | 7.42 | 7.23 | 12.75 |
| MISO | **1.44** | 2.37 | 4.12 | 3.90 | 7.54 |
| ERCO | **2.21** | 2.46 | 4.91 | 6.96 | 8.68 |
| PJM | **1.77** | 2.47 | 5.14 | 5.39 | 8.45 |
| ISNE | **1.80** | 2.52 | 7.75 | 8.09 | 11.61 |
| DUK | **2.56** | 2.57 | 7.64 | 7.64 | 12.73 |
| NYIS | **1.85** | 2.70 | 5.72 | 5.72 | 8.69 |
| FPL | **2.21** | 3.19 | 5.60 | 6.44 | 9.96 |
| PACE | **2.81** | 4.11 | 3.62 | 3.90 | 5.58 |
| CPLE | **4.21** | 4.28 | 10.00 | 9.72 | 15.44 |
| TEC | **3.91** | 4.53 | 6.90 | 7.24 | 11.44 |
| SCEG | **3.39** | 4.88 | 7.88 | 7.83 | 13.24 |

Bold = best source in that region.

### Calibrated bands (mean of 15 regions)

**80% target**

| Source | Method | Coverage | Normal weeks | Extreme weeks | Worst week | Width (% of demand) | Shortfall (GWh) |
|---|---|---|---|---|---|---|---|
| Official | Split conformal | 0.788 | 0.794 | 0.739 | 0.396 | 8.1 | 332 |
| Official | ACI | 0.800 | 0.801 | 0.795 | 0.556 | 9.3 | 287 |
| Official | Reset-ACI | 0.802 | 0.802 | 0.799 | 0.549 | 9.4 | 284 |
| Hybrid | Raw quantiles | 0.793 | 0.796 | 0.764 | 0.532 | 7.2 | 289 |
| Hybrid | Split conformal | 0.792 | 0.796 | 0.750 | 0.438 | 7.5 | 343 |
| Hybrid | ACI | 0.800 | 0.800 | 0.794 | 0.535 | 8.9 | 307 |
| Hybrid | Reset-ACI | 0.800 | 0.801 | 0.795 | 0.549 | 9.0 | 305 |
| Chronos | Raw quantiles | 0.739 | 0.747 | 0.661 | 0.417 | 17.9 | 1,259 |
| Chronos | ACI | 0.799 | 0.802 | 0.770 | 0.505 | 26.3 | 1,052 |
| Chronos | Reset-ACI | 0.803 | 0.806 | 0.768 | 0.501 | 27.1 | 1,048 |
| LightGBM | ACI | 0.798 | 0.802 | 0.756 | 0.529 | 27.3 | 1,071 |
| Naive | ACI | 0.800 | 0.802 | 0.782 | 0.502 | 42.9 | 1,297 |

**90% target**

| Source | Method | Coverage | Normal weeks | Extreme weeks | Worst week | Width (% of demand) | Shortfall (GWh) |
|---|---|---|---|---|---|---|---|
| Official | Split conformal | 0.887 | 0.890 | 0.859 | 0.554 | 11.1 | 178 |
| Official | ACI | 0.900 | 0.900 | 0.899 | 0.696 | 13.3 | 135 |
| Official | Reset-ACI | 0.901 | 0.901 | 0.900 | 0.691 | 13.4 | 131 |
| Hybrid | Split conformal | 0.891 | 0.894 | 0.859 | 0.572 | 10.6 | 187 |
| Hybrid | ACI | 0.900 | 0.901 | 0.892 | 0.673 | 13.5 | 152 |
| Hybrid | Reset-ACI | 0.900 | 0.901 | 0.892 | 0.681 | 13.6 | 152 |
| Chronos | ACI | 0.898 | 0.901 | 0.872 | 0.636 | 37.9 | 519 |
| Chronos | Reset-ACI | 0.900 | 0.903 | 0.874 | 0.637 | 38.7 | 511 |
| LightGBM | ACI | 0.899 | 0.902 | 0.867 | 0.673 | 38.4 | 536 |
| Naive | ACI | 0.900 | 0.901 | 0.892 | 0.659 | 59.2 | 606 |

Shortfall = total demand above the upper band, summed over the year (reserve that would have been missing).

![Coverage vs width](results/figures/fig2_coverage_width_80.png)

![Weekly coverage](results/figures/fig3_weekly_coverage_80.png)

### Significance tests (Wilcoxon, 15 regions)

| Comparison (A vs B) | Metric | Median A | Median B | A better in | p-value |
|---|---|---|---|---|---|
| hybrid vs official | MASE | 0.243 | 0.317 | 13/15 | 0.0004 |
| Chronos vs official | MASE | 0.681 | 0.317 | 1/15 | 0.0001 |
| LightGBM vs Chronos | MASE | 0.718 | 0.681 | 2/15 | 0.0015 |
| hybrid vs official | MAE in extreme weeks | 420.543 | 402.318 | 12/15 | 0.0026 |
| 80%: hybrid+ACI vs official+ACI | width | 8.413 | 8.251 | 9/15 | 0.1205 |
| 80%: hybrid+ACI vs official+ACI | reserve shortfall (MWh) | 243,940 | 226,190 | 7/15 | 0.2293 |
| 80%: ACI vs split (official) | worst week | 0.565 | 0.429 | 14/15 | 0.0008 |
| 80%: Reset-ACI vs ACI (official) | worst week | 0.548 | 0.565 | 3/15 | 0.5281 |
| 80%: Reset-ACI vs ACI (hybrid) | worst week | 0.565 | 0.571 | 2/15 | 1.0000 |
| 80%: ACI vs split (official) | extreme-week coverage | 0.793 | 0.740 | 12/15 | 0.0038 |
| 90%: hybrid+ACI vs official+ACI | width | 12.270 | 12.028 | 6/15 | 0.4887 |
| 90%: hybrid+ACI vs official+ACI | reserve shortfall (MWh) | 108,595 | 110,331 | 3/15 | 0.0181 |
| 90%: ACI vs split (official) | worst week | 0.702 | 0.601 | 15/15 | 0.0001 |
| 90%: Reset-ACI vs ACI (official) | worst week | 0.696 | 0.702 | 2/15 | 0.6803 |
| 90%: Reset-ACI vs ACI (hybrid) | worst week | 0.714 | 0.714 | 2/15 | 0.7865 |
| 90%: ACI vs split (official) | extreme-week coverage | 0.895 | 0.868 | 12/15 | 0.0026 |
| 80%: hybrid raw quantiles vs hybrid+ACI | coverage | 0.793 | 0.799 | 3/15 | 0.0479 |

### What the results say

1. **The hybrid is the most accurate forecast.** Chronos forecasting the official forecast's error cuts MASE from 0.325 to 0.255 (better in 13 of 15 regions, p = 0.0004), and it also wins in peak-demand weeks (12/15, p = 0.003).
2. **Better points do not give narrower calibrated bands.** Hybrid + ACI is not significantly narrower than official + ACI (p = 0.12 at 80%) and does not lower reserve shortfall.
3. **Adaptive calibration matters.** ACI beats split conformal on worst-week coverage by about 12 points (14/15, p = 0.0008) and holds 79.5% coverage in peak-demand weeks.
4. **The worst week still breaks.** Every method falls to about 55% coverage in its worst week (80% target); those weeks are not the peak-demand weeks.
5. **Reset-ACI is no better than ACI** (p > 0.5); a local variant tried on 2024 was also dominated (`results/variant_check_2024.md`).
6. **Chronos alone and a from-scratch LightGBM** beat seasonal naive but are far behind the operators' own forecasts.
7. **Extra checks:** a simple average of recent errors gets most of the hybrid's gain (MAPE 2.39% vs 2.29%),
   and ACI's 80% bands cover less in the U.S. afternoon (68-75%) than overnight (85-89%).
   See [docs/RESULTS.md](docs/RESULTS.md#4-extra-checks).

![Example week](results/figures/fig4_example_ERCO.png)


## Setup
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```
A GPU helps for forecast.py but is not required (chronos-bolt-small runs on CPU, just slower).
On Google Colab: upload this folder, `!pip install -r requirements.txt`, then run the scripts.

## Run (in order)
```bash
python src/download.py                                # ~1-2 GB of CSVs; skips files already in data/raw
python src/clean.py                                   # data/clean/<BA>.parquet, picks the 15 regions
python src/plot_check.py                              # results/plots/check_<BA>.png: demand vs forecast
python src/forecast.py amazon/chronos-bolt-small      # then again with amazon/chronos-bolt-base (GPU: see below)
python src/gbm.py                                     # from-scratch LightGBM baseline (CPU, ~30 s)
python src/tune.py amazon/chronos-bolt-small          # tunes Reset-ACI on 2024 only -> results/reset_params.json
python src/intervals.py amazon/chronos-bolt-small     # bands for every region/source/method -> results/intervals/
python src/summary.py amazon/chronos-bolt-small       # 2025 per-region coverage, width, shortfall
python src/evaluate.py amazon/chronos-bolt-small      # metrics, point accuracy, Wilcoxon tests
python src/figures.py amazon/chronos-bolt-small       # paper figures + results/table_main.tex
python src/extra_checks.py > results/extra_checks_chronos-bolt-small.txt   # simple baseline, coverage by hour, Holm
```

## Running Chronos on Colab
`notebooks/run_chronos_colab.ipynb` runs forecast.py for both models and tune.py on a free T4 GPU.
It takes a zip of `src/`, `requirements.txt`, `results/selected_bas.txt` and the selected
`data/clean/*.parquet` files, and returns `chronos_results.zip` (forecasts + tuned settings).
`python src/forecast.py dummy` runs the whole pipeline with a stand-in model when no GPU is around.

## Forecast setup (Step 2)
- Target day D = the 24 UTC hours ending D 01:00 .. D+1 00:00. Forecasts are issued at 12:00 UTC
  on D-1 from data up to that hour (36-step horizon, last 24 kept). Target days run 2023-07-01 to
  2025-12-31: H2 2023 warms up the calibration window, 2024 is validation, 2025 is test.
- Sources: `official`, `naive` (same hour a week earlier), `A` (Chronos on demand, median = point),
  `B` (official + Chronos forecast of the official error), `gbm` (LightGBM per region trained from
  scratch on 2019 to June 2023 with demand lags and calendar features, no weather; see src/gbm.py).
- Bands (conformal.py) are fixed at issue time and calibrate the upper and lower side separately
  on signed residuals, so a biased forecast gets an asymmetric band. M0 = Chronos q10/q90 (80% only:
  Bolt's quantiles stop at 0.1/0.9). M1 = 8-week rolling split conformal. M2 = ACI with hourly
  updates. M3 = M2 + CUSUM reset.
- tune.py picks the Reset-ACI setting with the best mean worst-week coverage on 2024 whose
  coverage is within 1 point of target and whose width is at most 10% above ACI's.

## Data notes
- If eia.gov blocks scripted downloads, save the `EIA930_BALANCE_<year>_<Jan_Jun|Jul_Dec>.csv`
  files from the Grid Monitor "Download the Data" page into `data/raw/` by hand.
- clean.py cleans 25 candidate regions and keeps the 15 largest that have a forecast on >= 95%
  of hours and, in every year 2019-2025, a forecast bias within 10% and a forecast MAPE under 7%.
  The list goes to `results/selected_bas.txt`. FPC fails (forecast about 22% below demand), and
  so does CISO: from 2024 its forecast dips at midday while reported demand does not.
- Hour alignment is checked for every region and month, not only CISO: the lag between forecast
  and demand with the highest correlation is in `results/lag_check.csv`. On 2019 H1, PJM's
  forecast was one hour late from February to June and is shifted back.

## Data files
Raw EIA-930 CSVs, cleaned parquet files and forecast files are not in this repository
(`data/` and `results/forecasts/` are gitignored). Run download.py and clean.py to rebuild them.

## What is tested
download/clean ran on all 14 real files. conformal.py has a synthetic heatwave test
(`python src/conformal.py`). Chronos-Bolt small and base were run on a Colab T4 GPU through the
notebook, and Reset-ACI was retuned on 2024 with all five sources (`results/reset_params.json`).
`python src/forecast.py dummy` runs the pipeline end to end without a GPU.

Unit tests in `tests/` cover the conformal bands (coverage on stationary noise, no look-ahead
past the issue time, asymmetric bands for a biased forecast, Reset-ACI alarms on a level shift),
forecast context windows and the extreme-week labelling. They need no GPU, model or data files
and run on every push and pull request (GitHub Actions):
```bash
pip install -r requirements-dev.txt
pytest          # unit tests
ruff check src tests
```

## License
Code is released under the [MIT License](LICENSE). EIA-930 data are published by the U.S.
Energy Information Administration and are not included here.
