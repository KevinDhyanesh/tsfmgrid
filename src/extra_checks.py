"""Extra checks on the 2025 test year: a simple error-average baseline, ACI coverage by
hour of day, which weeks are worst, Reset-ACI alarm counts and Holm-corrected p-values.

Run after intervals.py and evaluate.py (needs data/clean and results/intervals):
    python src/extra_checks.py > results/extra_checks_chronos-bolt-small.txt
"""
import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

from config import CAL_WINDOW_HOURS, selected_bas
from conformal import conformal_bands
from evaluate import extreme_weeks, mase_scale, week_id
from intervals import hours, load_params

TAG = "chronos-bolt-small"
point, hourly, worst, alarms = [], [], [], []
for ba in selected_bas():
    f = pd.read_parquet(f"results/intervals/{TAG}/{ba}.parquet")
    d = pd.read_parquet(f"data/clean/{ba}.parquet")
    err, issue = d.y - d.fc, pd.DatetimeIndex(f.issue_time)
    lags = []
    for k in range(1, 9):                      # same clock hour, 1..8 days back, only if known at issue
        t = f.index - pd.Timedelta(hours=24 * k)
        v = err.reindex(t).to_numpy().copy()
        v[t > issue] = np.nan
        lags.append(v)
    f["simple"] = f.official + np.nanmean(np.array(lags), axis=0)
    g = f[(f.index.year == 2025) & f.y.notna()]
    row = dict(ba=ba)
    for c in ["official", "B_q50", "simple"]:
        e = (g[c] - g.y).abs()
        row[f"mase_{c}"], row[f"mape_{c}"] = e.mean() / mase_scale(ba), 100 * (e / g.y).mean()
    e = g.y - g.official
    row["err_autocorr_24h"] = e.autocorr(24)
    point.append(row)
    wk, xw = week_id(g.index), extreme_weeks(g)
    for s in ["official", "B"]:
        lo, hi = g[f"lo_{s}_M2_80"], g[f"hi_{s}_M2_80"]
        ok = lo.notna() & hi.notna()
        c = ((g.y >= lo) & (g.y <= hi))[ok]
        hourly.append(c.groupby(c.index.hour).mean().rename((s, ba)))
        w = c.groupby(wk[ok.to_numpy()]).mean()
        worst.append(dict(ba=ba, source=s, worst_week=w.idxmin(), coverage=w.min(), is_extreme=w.idxmin() in xw))
        _, _, info = conformal_bands(hours(f.index), hours(f.issue_time), f.y.to_numpy(),
                                     f["official" if s == "official" else "B_q50"].to_numpy(), .2,
                                     CAL_WINDOW_HOURS, "reset", load_params())
        n = int((np.array(info["alarms"]) >= hours(pd.DatetimeIndex(["2025-01-01"]))[0]).sum())
        alarms.append(dict(ba=ba, source=s, alarms_2025=n))

p = pd.DataFrame(point).set_index("ba")
print(p.round(3).to_string(), "\nmean", p.mean().round(3).to_dict(), "\nmean without SOCO", p.drop("SOCO").mean().round(3).to_dict())
for a, b, q in [("B_q50", "simple", p), ("simple", "official", p), ("B_q50", "official", p.drop("SOCO"))]:
    x, y = q[f"mase_{a}"], q[f"mase_{b}"]
    print(f"{a} vs {b} (n={len(q)}): better in {(x < y).sum()}, p={wilcoxon(x, y).pvalue:.5f}")
print("\nACI 80% coverage by UTC hour\n", pd.concat(hourly, axis=1).T.groupby(level=0).mean().T.round(3).to_string())
print(pd.DataFrame(worst).round(3).to_string())
a = pd.DataFrame(alarms)
print(a.groupby("source").alarms_2025.agg(["sum", "min", "max"]))
rng = np.random.default_rng(0)
print("worst of 52 weeks if misses were independent:",
      {t: round(float((rng.binomial(168, t, (5000, 52)) / 168).min(1).mean()), 3) for t in (.8, .9)})
t = pd.read_csv(f"results/tests_{TAG}.csv").sort_values("p_value")
n = len(t)
t["holm_p"] = np.minimum(1, np.maximum.accumulate(t.p_value.to_numpy() * (n - np.arange(n))))
print(t[["test", "p_value", "holm_p"]].round(4).to_string(index=False))
