"""Tune Reset-ACI (M3) on the 2024 validation year only. 2025+ is never read.

For each setting in the grid, M3 bands are built for every selected BA, source and level
(bands run from FC_START so the window is warm; only 2024 target hours are scored).
The paper's claim is about bad weeks, so the objective is worst-week coverage: a setting
is acceptable if its mean |coverage - target| is within TOL and its mean band width is at
most MAX_WIDTH_RATIO times plain ACI's (M2). Among acceptable settings the one with the
highest mean worst-week coverage wins (ties: narrower); if none is acceptable, the one
closest to target coverage wins.
Writes results/reset_params.json and results/tune_grid.csv.

Usage: python src/tune.py amazon/chronos-bolt-small   (or dummy: official and naive only)
"""
import itertools
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace

import numpy as np
import pandas as pd

from config import ALPHAS, CAL_WINDOW_HOURS, RESULTS_DIR, VALIDATION_YEAR, selected_bas
from conformal import RESET_DEFAULT, conformal_bands
from forecast import model_tag
from intervals import PARAMS_FILE, SOURCES, available, hours, load_forecasts

GRID = dict(h=[10, 20, 40, 80], k=[0.05, 0.1, 0.2], boost=[1.0, 2.0, 4.0], short_window=[168, 336])
TOL = 0.01
MAX_WIDTH_RATIO = 1.10


def load(tag: str) -> dict:
    data = {}
    for ba in selected_bas():
        f = load_forecasts(tag, ba)
        f = f[f.index.year <= VALIDATION_YEAR]            # never touch the test period
        data[ba] = f
    return data


def score(data: dict, sources: dict, method: str, params) -> dict:
    rows = []
    for ba, f in data.items():
        t, iss, y = hours(f.index), hours(f["issue_time"]), f["y"].to_numpy()
        val = (f.index.year == VALIDATION_YEAR) & ~np.isnan(y)
        week = f.index.isocalendar().week.to_numpy()[val]
        for src, pcol in sources.items():
            for alpha in ALPHAS:
                lo, hi, info = conformal_bands(t, iss, y, f[pcol].to_numpy(), alpha,
                                               CAL_WINDOW_HOURS, method, params)
                cov = ((y >= lo) & (y <= hi))[val]
                wk = pd.Series(cov).groupby(week).mean()
                rows.append(dict(gap=abs(cov.mean() - (1 - alpha)),
                                 worst_week=wk.min() - (1 - alpha),
                                 width=np.nanmean((hi - lo)[val]) / np.nanmean(y[val])))
    r = pd.DataFrame(rows)
    return dict(cov_gap=r.gap.mean(), worst_week_vs_target=r.worst_week.mean(), rel_width=r.width.mean())


def _run(args):
    data, sources, p = args
    return {**asdict(p), **score(data, sources, "reset", p)}


def main() -> int:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    tag = model_tag(sys.argv[1])
    data = load(tag)
    sources = available(next(iter(data.values())))
    if tag == "dummy":   # the stand-in model's A/B columns are not real forecasts
        sources = {k: v for k, v in sources.items() if k not in ("A", "B")}
    print(f"tuning on sources: {list(sources)}")
    base = score(data, sources, "aci", RESET_DEFAULT)
    print(f"M2 (ACI) on {VALIDATION_YEAR}: {base}")

    combos = [replace(RESET_DEFAULT, **dict(zip(GRID, v))) for v in itertools.product(*GRID.values())]
    with ProcessPoolExecutor() as ex:
        res = pd.DataFrame(list(ex.map(_run, [(data, sources, p) for p in combos])))
    res["acceptable"] = (res.cov_gap <= TOL) & (res.rel_width <= MAX_WIDTH_RATIO * base["rel_width"])
    res = res.sort_values(["acceptable", "worst_week_vs_target", "rel_width"], ascending=[False, False, True])
    if not res.acceptable.any():
        res = res.sort_values("cov_gap")
    res.to_csv(RESULTS_DIR / "tune_grid.csv", index=False)
    best = res.iloc[0]
    params = {k: (int(best[k]) if k in ("short_window", "hold") else float(best[k]))
              for k in asdict(RESET_DEFAULT)}
    PARAMS_FILE.write_text(json.dumps(dict(params=params, tuned_on=VALIDATION_YEAR, forecasts=tag,
                                           sources=list(sources), aci_baseline=base,
                                           result={k: float(best[k]) for k in ("cov_gap", "worst_week_vs_target", "rel_width")}),
                                      indent=2))
    print(res.head(8).to_string(index=False))
    print(f"\nchosen: {params}\nwritten to {PARAMS_FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
