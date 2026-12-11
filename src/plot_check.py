"""Plot demand vs the official forecast for a check of hour alignment.

For each BA in data/clean, draws one week from every month that is in the data
(first full Mon-Sun week) and saves results/plots/check_<BA>.png. Peaks of the
two lines should sit on the same hour.
Usage: python src/plot_check.py [BA ...]
"""
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from config import CLEAN_DIR, RESULTS_DIR


def plot_ba(ba: str) -> None:
    d = pd.read_parquet(CLEAN_DIR / f"{ba}.parquet")
    months = sorted(set(d.index.tz_localize(None).to_period("M")))
    # at most 12 panels, spread evenly over the period
    step = max(1, len(months) // 12)
    months = months[::step][:12]
    fig, axes = plt.subplots(len(months), 1, figsize=(9, 1.8 * len(months)), squeeze=False)
    for ax, m in zip(axes[:, 0], months):
        start = pd.Timestamp(m.start_time, tz="UTC")
        start += pd.Timedelta(days=(7 - start.weekday()) % 7)
        w = d.loc[start: start + pd.Timedelta(days=7)]
        if len(w) < 24:  # partial month at the edge of the data
            w = d.loc[pd.Timestamp(m.start_time, tz="UTC"):].head(24 * 7)
        ax.plot(w.index, w["y"], lw=1.2, label="demand")
        ax.plot(w.index, w["fc"], lw=1.0, ls="--", label="official forecast")
        ax.set_title(f"{ba} {m}", fontsize=9, loc="left")
        ax.tick_params(labelsize=7)
    axes[0, 0].legend(fontsize=7, loc="upper right")
    fig.tight_layout()
    out = RESULTS_DIR / "plots"
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / f"check_{ba}.png", dpi=110)
    plt.close(fig)


def main() -> int:
    bas = sys.argv[1:] or sorted(p.stem for p in CLEAN_DIR.glob("*.parquet"))
    for ba in bas:
        plot_ba(ba)
        print(f"saved results/plots/check_{ba}.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
