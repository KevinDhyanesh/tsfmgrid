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
python src/forecast.py amazon/chronos-bolt-small      # then again with amazon/chronos-bolt-base
python src/evaluate.py                                # writes results/metrics.csv
```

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
4. evaluate.py: Reset-ACI settings (RESET_DEFAULT in conformal.py) are a starting guess.
   On a synthetic test it over-covered (~88% for an 80% target), meaning the shift alarm
   fires too often. Tune threshold / drift on 2024 (validation) only, never on 2025+.

## What is tested already
conformal.py and evaluate.py were run end to end on synthetic data with a simulated
heatwave. download/clean/forecast have not been run on the real EIA files yet.
