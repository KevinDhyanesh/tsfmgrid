"""Quick 2025 (test) summary of every band: coverage, worst-week coverage, width, shortfall.

Averages over the selected BAs; writes results/summary_<model_tag>.csv.
Full metrics (extreme weeks, MASE, Wilcoxon) come in evaluate.py (Step 3).
Usage: python src/summary.py amazon/chronos-bolt-small
"""
import re
import sys

import pandas as pd

from config import RESULTS_DIR, TEST_START, selected_bas
from forecast import model_tag


def main() -> int:
    tag = model_tag(sys.argv[1])
    rows = []
    for ba in selected_bas():
        f = pd.read_parquet(RESULTS_DIR / "intervals" / tag / f"{ba}.parquet")
        g = f[(f.index >= TEST_START) & (f.index.year == 2025) & f["y"].notna()]
        wk = g.index.isocalendar().week
        for col in [c for c in g.columns if c.startswith("lo_")]:
            src, m, pct = re.match(r"lo_(.+)_(M\d)_(\d+)", col).groups()
            lo, hi = g[col], g[f"hi_{src}_{m}_{pct}"]
            cov = (g.y >= lo) & (g.y <= hi)
            rows.append(dict(ba=ba, source=src, method=m, level=int(pct), coverage=cov.mean(),
                             worst_week=cov.groupby(wk).mean().min(),
                             rel_width_pct=100 * ((hi - lo) / g.y).mean(),
                             shortfall_gwh=(g.y - hi).clip(lower=0).sum() / 1000))
    r = pd.DataFrame(rows)
    r.to_csv(RESULTS_DIR / f"summary_{tag}.csv", index=False)
    s = r.groupby(["level", "source", "method"])[["coverage", "worst_week", "rel_width_pct", "shortfall_gwh"]].mean()
    print(s.round(3).to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
