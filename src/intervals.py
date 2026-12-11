"""Build prediction bands for every BA, forecast source, method and level.

Reads results/forecasts/<model_tag>/<BA>.parquet (from forecast.py) and writes
results/intervals/<model_tag>/<BA>.parquet: the forecast file plus columns
    lo_<source>_<method>_<pct>, hi_<source>_<method>_<pct>
for source in official, naive, A (Chronos), B (hybrid), gbm (LightGBM, if gbm.py has run); method in M0..M3; pct in 80, 90.
M0 exists only for A and B at 80%. Reset-ACI settings come from
results/reset_params.json if tune.py has written it, else conformal.RESET_DEFAULT.

Usage: python src/intervals.py amazon/chronos-bolt-small   (or dummy)
"""
import json
import sys
from dataclasses import asdict

import numpy as np
import pandas as pd

from config import ALPHAS, CAL_WINDOW_HOURS, RESULTS_DIR, selected_bas
from conformal import RESET_DEFAULT, ResetParams, conformal_bands, raw_quantile_bands
from forecast import model_tag

SOURCES = {"official": "official", "naive": "naive", "A": "A_q50", "B": "B_q50", "gbm": "gbm"}
METHODS = {"M1": "split", "M2": "aci", "M3": "reset"}
PARAMS_FILE = RESULTS_DIR / "reset_params.json"


def load_params() -> ResetParams:
    if PARAMS_FILE.exists():
        return ResetParams(**json.loads(PARAMS_FILE.read_text())["params"])
    return RESET_DEFAULT


def hours(idx) -> np.ndarray:
    return (pd.DatetimeIndex(idx).as_unit("s").asi8 // 3600).astype(np.int64)


def load_forecasts(tag: str, ba: str) -> pd.DataFrame:
    """Forecast file for one model tag, plus the LightGBM column from gbm.py when it exists."""
    f = pd.read_parquet(RESULTS_DIR / "forecasts" / tag / f"{ba}.parquet")
    g = RESULTS_DIR / "forecasts" / "gbm" / f"{ba}.parquet"
    if "gbm" not in f.columns and g.exists():
        f["gbm"] = pd.read_parquet(g, columns=["gbm"])["gbm"].reindex(f.index)
    return f


def available(f: pd.DataFrame, sources=SOURCES) -> dict:
    return {k: v for k, v in sources.items() if v in f.columns}


def bands_for(f: pd.DataFrame, params: ResetParams, sources=SOURCES, alphas=ALPHAS) -> dict:
    t, iss = hours(f.index), hours(f["issue_time"])
    y = f["y"].to_numpy()
    cols = {}
    for src, pcol in available(f, sources).items():
        point = f[pcol].to_numpy()
        for alpha in alphas:
            pct = int(round(100 * (1 - alpha)))
            for m, kind in METHODS.items():
                lo, hi, _ = conformal_bands(t, iss, y, point, alpha, CAL_WINDOW_HOURS, kind, params)
                cols[f"lo_{src}_{m}_{pct}"], cols[f"hi_{src}_{m}_{pct}"] = lo, hi
            if src in ("A", "B") and pct == 80:
                lo, hi = raw_quantile_bands(f[f"{src}_q10"].to_numpy(), f[f"{src}_q90"].to_numpy())
                cols[f"lo_{src}_M0_80"], cols[f"hi_{src}_M0_80"] = lo, hi
    return cols


def main() -> int:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    tag = model_tag(sys.argv[1])
    out_dir = RESULTS_DIR / "intervals" / tag
    out_dir.mkdir(parents=True, exist_ok=True)
    params = load_params()
    print(f"Reset-ACI settings: {asdict(params)}")
    for ba in selected_bas():
        f = load_forecasts(tag, ba)
        out = pd.concat([f, pd.DataFrame(bands_for(f, params), index=f.index)], axis=1)
        out.to_parquet(out_dir / f"{ba}.parquet")
        test = out.index >= "2025-01-01"
        y = out.loc[test, "y"]
        cov = {k: ((y >= out.loc[test, f"lo_{k}_80"]) & (y <= out.loc[test, f"hi_{k}_80"])).mean()
               for k in ["official_M1", "official_M3", "B_M3", "gbm_M3"] if f"lo_{k}_80" in out}
        print(f"{ba}: 2025 coverage at 80% " + ", ".join(f"{k} {v:.3f}" for k, v in cov.items()))
    print(f"saved to {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
