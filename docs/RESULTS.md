# Results on the 2025 test year

15 balancing authorities, day-ahead forecasts issued at 12:00 UTC the day before, Chronos-Bolt
small (base gives the same conclusions: `results/tests_chronos-bolt-base.csv`). Reset-ACI was
tuned on 2024 only. "Extreme weeks" are each region's 5 highest-peak-demand weeks of 2025.
Tests are paired Wilcoxon signed-rank tests across the 15 regions (`results/tests_chronos-bolt-small.csv`).

## 1. The zero-shot hybrid is the most accurate point forecast
| Source | MAPE % | MASE |
|---|---|---|
| Hybrid (official + Chronos on the official error) | 2.29 | 0.255 |
| Official BA forecast | 2.88 | 0.325 |
| Chronos on demand | 6.46 | 0.679 |
| LightGBM from scratch | 6.75 | 0.725 |
| Seasonal naive | 10.76 | 1.131 |

- Hybrid beats official in 13 of 15 regions (p = 0.0004; base model 12/15, p = 0.002) and also
  in peak-demand weeks (12/15, p = 0.003).
- Chronos alone and LightGBM are far behind the operators' own forecasts (Fig. 1).
- Caveat: SOCO's gain (MASE 0.13 -> 0.05) is unusually large because its official errors repeat
  almost exactly from day to day.

## 2. Better points do not give narrower calibrated bands
- 80% bands with ACI: hybrid 8.9% of demand vs official 9.3% on average, but not significant
  across regions (better in 9/15, p = 0.12; at 90%: 6/15, p = 0.49).
- Reserve shortfall (sum of demand above the upper band) is not lower for the hybrid; at 90% it
  is slightly higher (better in 3/15, p = 0.02).
- Raw Chronos quantiles on the hybrid (M0) are already close to calibrated: 79.3% for an 80%
  target, with the narrowest band of all (7.2%).

## 3. Adaptive calibration matters; the worst week still breaks
| 80% target, official forecast | Coverage | Extreme weeks | Worst week | Width % |
|---|---|---|---|---|
| Split conformal (M1) | 0.788 | 0.739 | 0.396 | 8.1 |
| ACI (M2) | 0.800 | 0.795 | 0.556 | 9.3 |
| Reset-ACI (M3) | 0.802 | 0.799 | 0.549 | 9.4 |

- ACI vs split: worst week +12.5 points (better in 14/15, p = 0.0008), peak-demand-week coverage
  +6 points (12/15, p = 0.004). Same pattern at 90% and for every source (Fig. 2, Fig. 3).
- With ACI, coverage in peak-demand weeks holds (79.5%). The weeks that break calibration are
  not the peak-demand weeks: the worst week is still about 55% for an 80% target.
- Reset-ACI is no better than ACI on worst-week coverage (official: better in 3/15, p = 0.53;
  hybrid: 2/15, p = 1.0). A local variant tried on 2024 was also dominated
  (`results/variant_check_2024.md`).

## 4. Extra checks
From `src/extra_checks.py`; full output in `results/extra_checks_chronos-bolt-small.txt`.

- **Much of the hybrid's gain is simple bias correction.** Adding the average error at the same
  hour over the last 8 days to the official forecast already gives MAPE 2.39% and MASE 0.268. The
  hybrid (2.29%, 0.255) is better in all 15 regions (p < 0.001), but by a small margin.
- **ACI coverage is uneven through the day.** The 80% bands cover 85-89% of hours at 05:00-10:00 UTC
  (overnight in the U.S.) but only 68-75% at 18:00-23:00 UTC (afternoon).
- **SOCO does not drive the result.** Without it the hybrid still beats official in 12 of 14 regions
  (MASE 0.270 vs 0.339, p < 0.001).
- **Worst weeks are rarely peak-demand weeks:** 3 of 30 region and source pairs.
- **The main results survive Holm correction** over all 17 tests: hybrid vs official MASE (0.006) and
  ACI vs split worst week (0.011 at 80%, 0.001 at 90%). The hybrid's higher shortfall at 90% does not (0.16).
- **Assumption:** the official forecast is taken to be available at the 12:00 UTC issue time the day before.
  The data do not confirm when each operator submitted it.

## Figures and table
- `results/figures/fig1_mase.pdf`: MASE per region and source.
- `results/figures/fig2_coverage_width_80.pdf`: coverage (all weeks, worst week) vs width.
- `results/figures/fig3_weekly_coverage_80.pdf`: distribution of weekly coverage, split vs ACI vs Reset-ACI.
- `results/figures/fig4_example_ERCO.pdf`: bands in ERCO's peak-demand week.
- `results/table_main.tex`: main table (80% and 90%).
