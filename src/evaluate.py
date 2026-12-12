"""Step 3: full evaluation on the 2025 test year.

Inputs: results/intervals/<model_tag>/<BA>.parquet (from intervals.py) and data/clean.
Outputs:
    results/metrics_<model_tag>.csv   one row per BA x source x method x level
    results/point_<model_tag>.csv     point accuracy (MAE, MAPE, MASE) per BA x source
    results/tests_<model_tag>.csv     paired Wilcoxon signed-rank tests across BAs
    results/extreme_weeks.csv         the weeks labelled extreme for each BA

Extreme weeks: for each BA, the 5 ISO weeks of 2025 with the highest weekly peak demand
(about 10% of weeks); all other weeks are normal. The label uses realised demand, so it is
an evaluation stratum, not something a forecaster could know in advance.
MASE: MAE in 2025 divided by the MAE of the one-week seasonal naive over 2019-2024.

Usage: python src/evaluate.py amazon/chronos-bolt-small
"""
import re
import sys

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

from config import CLEAN_DIR, RESULTS_DIR, TEST_START, selected_bas
from forecast import model_tag

N_EXTREME = 5
POINT = {"official": "official", "naive": "naive", "A": "A_q50", "B": "B_q50", "gbm": "gbm"}


def week_id(idx: pd.DatetimeIndex) -> np.ndarray:
    iso = idx.isocalendar()
    return (iso.year * 100 + iso.week).to_numpy()


def extreme_weeks(g: pd.DataFrame) -> set:
    peaks = g["y"].groupby(week_id(g.index)).max()
    peaks = peaks[g["y"].groupby(week_id(g.index)).count() >= 24 * 5]   # skip partial weeks
    return set(peaks.nlargest(N_EXTREME).index)


def mase_scale(ba: str) -> float:
    y = pd.read_parquet(CLEAN_DIR / f"{ba}.parquet")["y"]
    y = y[y.index < TEST_START]
    return float((y - y.shift(168)).abs().mean())


def evaluate(tag: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    rows, prow, ext = [], [], []
    for ba in selected_bas():
        f = pd.read_parquet(RESULTS_DIR / "intervals" / tag / f"{ba}.parquet")
        g = f[(f.index >= TEST_START) & (f.index.year == 2025) & f["y"].notna()]
        wk = week_id(g.index)
        xw = extreme_weeks(g)
        is_ext = np.isin(wk, list(xw))
        ext += [dict(ba=ba, week=w) for w in sorted(xw)]
        scale = mase_scale(ba)
        for src, col in POINT.items():
            if col in g:
                e = (g[col] - g["y"]).abs()
                prow.append(dict(ba=ba, source=src, mae_mw=e.mean(), mape_pct=100 * (e / g["y"]).mean(),
                                 mase=e.mean() / scale, mae_extreme_mw=e[is_ext].mean(),
                                 mae_normal_mw=e[~is_ext].mean()))
        for lo_col in [c for c in g.columns if c.startswith("lo_")]:
            src, m, pct = re.match(r"lo_(.+)_(M\d)_(\d+)", lo_col).groups()
            lo, hi = g[lo_col], g[f"hi_{src}_{m}_{pct}"]
            ok = lo.notna() & hi.notna()
            cov = ((g["y"] >= lo) & (g["y"] <= hi))[ok]
            weekly = cov.groupby(wk[ok.to_numpy()]).mean()
            width = (hi - lo)[ok]
            short = (g["y"] - hi).clip(lower=0)[ok]
            rows.append(dict(
                ba=ba, source=src, method=m, level=int(pct),
                coverage=cov.mean(), coverage_normal=cov[~is_ext[ok.to_numpy()]].mean(),
                coverage_extreme=cov[is_ext[ok.to_numpy()]].mean(),
                worst_week=weekly.min(), weeks_below_target_pct=100 * (weekly < int(pct) / 100 - 0.10).mean(),
                width_mw=width.mean(), width_pct=100 * (width / g["y"][ok]).mean(),
                shortfall_mwh=short.sum(), shortfall_extreme_mwh=short[is_ext[ok.to_numpy()]].sum(),
                upper_miss=(g["y"][ok] > hi[ok]).mean(), lower_miss=(g["y"][ok] < lo[ok]).mean(),
            ))
    return pd.DataFrame(rows), pd.DataFrame(prow), pd.DataFrame(ext)


def paired(df: pd.DataFrame, value: str, a: dict, b: dict, label: str, better: str) -> dict:
    """Wilcoxon signed-rank across BAs for value(a) - value(b)."""
    sel = lambda d: df.loc[np.logical_and.reduce([df[k] == v for k, v in d.items()])].set_index("ba")[value]
    x, y = sel(a), sel(b)
    x, y = x.align(y, join="inner")
    d = x - y
    p = wilcoxon(x, y).pvalue if (d != 0).any() else 1.0
    return dict(test=label, metric=value, n=len(d), median_a=x.median(), median_b=y.median(),
                median_diff=d.median(), a_better_in=int((d < 0).sum() if better == "lower" else (d > 0).sum()),
                p_value=p)


def tests(m: pd.DataFrame, p: pd.DataFrame) -> pd.DataFrame:
    t = [paired(p, "mase", {"source": "B"}, {"source": "official"}, "hybrid vs official: MASE", "lower"),
         paired(p, "mase", {"source": "A"}, {"source": "official"}, "Chronos vs official: MASE", "lower"),
         paired(p, "mase", {"source": "gbm"}, {"source": "A"}, "LightGBM vs Chronos: MASE", "lower"),
         paired(p, "mae_extreme_mw", {"source": "B"}, {"source": "official"}, "hybrid vs official: MAE in extreme weeks", "lower")]
    for lvl in (80, 90):
        L = {"level": lvl}
        t += [
            paired(m, "width_pct", {**L, "source": "B", "method": "M2"}, {**L, "source": "official", "method": "M2"},
                   f"{lvl}%: hybrid+ACI vs official+ACI: width", "lower"),
            paired(m, "shortfall_mwh", {**L, "source": "B", "method": "M2"}, {**L, "source": "official", "method": "M2"},
                   f"{lvl}%: hybrid+ACI vs official+ACI: reserve shortfall", "lower"),
            paired(m, "worst_week", {**L, "source": "official", "method": "M2"}, {**L, "source": "official", "method": "M1"},
                   f"{lvl}%: ACI vs split (official): worst week", "higher"),
            paired(m, "worst_week", {**L, "source": "official", "method": "M3"}, {**L, "source": "official", "method": "M2"},
                   f"{lvl}%: Reset-ACI vs ACI (official): worst week", "higher"),
            paired(m, "worst_week", {**L, "source": "B", "method": "M3"}, {**L, "source": "B", "method": "M2"},
                   f"{lvl}%: Reset-ACI vs ACI (hybrid): worst week", "higher"),
            paired(m, "coverage_extreme", {**L, "source": "official", "method": "M2"}, {**L, "source": "official", "method": "M1"},
                   f"{lvl}%: ACI vs split (official): extreme-week coverage", "higher"),
        ]
    t += [paired(m, "coverage", {"level": 80, "source": "B", "method": "M0"}, {"level": 80, "source": "B", "method": "M2"},
                 "80%: hybrid raw quantiles vs hybrid+ACI: coverage", "higher")]
    return pd.DataFrame(t)


def main() -> int:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    tag = model_tag(sys.argv[1])
    m, p, ext = evaluate(tag)
    t = tests(m, p)
    m.to_csv(RESULTS_DIR / f"metrics_{tag}.csv", index=False)
    p.to_csv(RESULTS_DIR / f"point_{tag}.csv", index=False)
    t.to_csv(RESULTS_DIR / f"tests_{tag}.csv", index=False)
    ext.to_csv(RESULTS_DIR / "extreme_weeks.csv", index=False)
    pd.set_option("display.width", 200)
    print(p.groupby("source")[["mape_pct", "mase"]].mean().round(3))
    cols = ["coverage", "coverage_normal", "coverage_extreme", "worst_week", "width_pct", "shortfall_mwh"]
    print(m.groupby(["level", "source", "method"])[cols].mean().round(3).to_string())
    print(t.round(4).to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
