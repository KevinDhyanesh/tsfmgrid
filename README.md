# Calibrated uncertainty bands for U.S. grid operators' day-ahead load forecasts

Zero-shot Chronos-Bolt + adaptive conformal prediction on EIA-930 data.
See CLAUDE.md for the full project brief.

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
python src/evaluate.py                                # writes results/metrics.csv (Step 3)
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

## Things to check on the first real run
1. clean.py: are the column names right? (EIA renames columns sometimes; edit COL_* at the top.)
2. clean.py: is every BA in the BAS list present? Swap out any that are missing or messy.
3. results/data_corrections.md: read it. Verify the CISO one-hour shift on a plot
   (official forecast and demand peaks should line up after the fix).
4. Reset-ACI settings: `results/reset_params.json` currently holds a setting tuned on the official
   and naive forecasts only. Rerun tune.py once the Chronos forecasts exist.

## What is tested already
download/clean ran on all 14 real files. conformal.py has a synthetic heatwave test
(`python src/conformal.py`). forecast/tune/intervals ran end to end on real data with the
`dummy` model; the Chronos models themselves have not been run yet (no GPU or Hugging Face here).
