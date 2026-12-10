"""Shared settings for the pipeline."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
CLEAN_DIR = ROOT / "data" / "clean"
RESULTS_DIR = ROOT / "results"

YEARS = range(2019, 2026)  # 2019 .. 2025 inclusive
HALVES = ("Jan_Jun", "Jul_Dec")
URL = "https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_BALANCE_{year}_{half}.csv"

# Candidate BAs: the 25 largest by mean demand in the 2019 Jan-Jun file.
# clean.py cleans all of them, then keeps the N_BAS largest that pass the quality
# checks below and writes that list to results/selected_bas.txt.
CANDIDATE_BAS = [
    "PJM", "MISO", "ERCO", "SWPP", "SOCO", "CISO", "TVA", "NYIS", "FPL",
    "ISNE", "DUK", "CPLE", "BPAT", "FPC", "PACE", "PSCO", "NEVP", "LGEE",
    "AZPS", "SRP", "LDWP", "WACM", "AECI", "SCEG", "TEC",
]
N_BAS = 15
MIN_PCT_BOTH = 95.0     # % of hours with both demand and forecast
MAX_ABS_BIAS_PCT = 10.0 # worst calendar year of |mean (forecast - demand) / demand|; FPC is about -22%
MAX_YEAR_MAPE_PCT = 7.0 # worst calendar year of forecast MAPE; catches forecast/demand mismatches
SELECTED_FILE = Path(__file__).resolve().parents[1] / "results" / "selected_bas.txt"


def selected_bas() -> list[str]:
    """BAs chosen by clean.py; used by every later script."""
    return SELECTED_FILE.read_text().split()

# Column names in the BALANCE files (EIA has renamed columns before: edit here).
COL_BA = "Balancing Authority"
COL_UTC = "UTC Time at End of Hour"
COL_FC = "Demand Forecast (MW)"
COL_DEMAND = "Demand (MW)"
COL_DEMAND_ADJ = "Demand (MW) (Adjusted)"

VALIDATION_YEAR = 2024
TEST_START = "2025-01-01"

# ---- Step 2: forecasting and intervals --------------------------------------
# Day-ahead setup: forecasts for UTC day D (hours ending D 01:00 .. D+1 00:00) are
# issued at ISSUE_HOUR_UTC on day D-1, using data up to and including that hour.
ISSUE_HOUR_UTC = 12          # 12:00 UTC = 7-8 am Eastern, 4-5 am Pacific
FC_START = "2023-07-01"      # first target day: H2 2023 is warm-up/calibration only
FC_END = "2025-12-31"        # last target day
CONTEXT_HOURS = 2048         # Chronos-Bolt context length
QUANTILES = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]   # Chronos-Bolt's native levels
MODELS = ["amazon/chronos-bolt-small", "amazon/chronos-bolt-base"]

ALPHAS = [0.2, 0.1]          # 80% and 90% intervals
CAL_WINDOW_HOURS = 24 * 56   # 8-week calibration window for M1-M3
