"""Paper figures and the main table, from evaluate.py outputs.

Writes results/figures/fig*.pdf (+ .png previews) sized for an IEEE column (3.5 in)
and results/table_main.tex.
Usage: python src/figures.py amazon/chronos-bolt-small
"""
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from config import RESULTS_DIR, TEST_START
from evaluate import extreme_weeks, week_id
from forecast import model_tag

# fixed colour per forecast source (validated categorical order), never re-assigned
COLOR = {"official": "#257de0", "B": "#f47230", "A": "#00b894", "gbm": "#f2a600", "naive": "#ee7fac"}
NAME = {"official": "Official", "B": "Hybrid", "A": "Chronos", "gbm": "LightGBM", "naive": "Seasonal naive"}
MNAME = {"M0": "Raw quantiles", "M1": "Split CP", "M2": "ACI", "M3": "Reset-ACI"}
MARK = {"M0": "D", "M1": "s", "M2": "o", "M3": "^"}
INK, INK2, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"
COL_W = 3.5

plt.rcParams.update({
    "font.size": 7.5, "axes.labelsize": 7.5, "axes.titlesize": 8, "legend.fontsize": 6.5,
    "xtick.labelsize": 6.5, "ytick.labelsize": 6.5, "axes.edgecolor": INK2, "axes.labelcolor": INK,
    "xtick.color": INK2, "ytick.color": INK2, "text.color": INK, "axes.linewidth": 0.6,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.5, "axes.axisbelow": True,
    "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": 1.2,
    "pdf.fonttype": 42, "savefig.dpi": 300, "savefig.bbox": "tight",
})


def save(fig, name: str) -> None:
    out = RESULTS_DIR / "figures"
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / f"{name}.pdf")
    fig.savefig(out / f"{name}.png", dpi=200)
    plt.close(fig)
    print(f"saved results/figures/{name}.pdf")


def fig_mase(p: pd.DataFrame) -> None:
    """Point accuracy per region: MASE of each source, regions sorted by official MASE."""
    w = p.pivot(index="ba", columns="source", values="mase").sort_values("official")
    fig, ax = plt.subplots(figsize=(COL_W, 2.4))
    y = np.arange(len(w))
    for s in ["official", "B", "A", "gbm", "naive"]:
        ax.scatter(w[s], y, s=14, color=COLOR[s], label=NAME[s], zorder=3 if s != "B" else 4,
                   edgecolor="white", linewidth=0.6)
    ax.hlines(y, w.min(axis=1), w.max(axis=1), color=GRID, linewidth=1, zorder=1)
    ax.set_yticks(y, w.index)
    ax.set_xlabel("MASE, 2025 (lower is better)")
    ax.set_xlim(0, None)
    ax.legend(ncol=3, loc="lower center", bbox_to_anchor=(0.45, 1.0), frameon=False, handletextpad=0.2,
              columnspacing=0.8)
    save(fig, "fig1_mase")


def fig_cov_width(m: pd.DataFrame, level: int = 80) -> None:
    """Mean coverage vs mean width for every source x method (log width axis)."""
    g = m[m.level == level].groupby(["source", "method"])[["coverage", "width_pct", "worst_week"]].mean().reset_index()
    fig, axes = plt.subplots(1, 2, figsize=(COL_W, 1.9), sharex=True)
    for ax, col, lab in [(axes[0], "coverage", "Coverage, all weeks"), (axes[1], "worst_week", "Coverage, worst week")]:
        for s in ["official", "B", "A", "gbm", "naive"]:
            d = g[g.source == s].set_index("method")
            ms = [mm for mm in ["M1", "M2", "M3"] if mm in d.index]
            ax.plot(d.loc[ms, "width_pct"], d.loc[ms, col], color=COLOR[s], linewidth=0.8, zorder=2)
            for mm in d.index:
                ax.scatter(d.loc[mm, "width_pct"], d.loc[mm, col], marker=MARK[mm], s=16, color=COLOR[s],
                           edgecolor="white", linewidth=0.5, zorder=3)
        ax.axhline(level / 100, color=INK2, linewidth=0.7, linestyle=(0, (3, 2)))
        ax.set_xscale("log")
        ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
        ax.set_xticks([5, 10, 20, 50], ["5", "10", "20", "50"])
        ax.set_xlabel("Mean width, % of demand")
        ax.set_title(lab, loc="left")
    axes[0].set_ylim(0.70, 0.83)
    axes[1].set_ylim(0.15, 0.85)
    src_h = [plt.Line2D([], [], color=COLOR[s], marker="o", linestyle="-", markersize=3.5, label=NAME[s])
             for s in ["official", "B", "A", "gbm", "naive"]]
    m_h = [plt.Line2D([], [], color=INK2, marker=MARK[k], linestyle="", markersize=3.5, label=MNAME[k])
           for k in ["M0", "M1", "M2", "M3"]]
    fig.legend(handles=src_h + m_h, ncol=5, loc="lower center", bbox_to_anchor=(0.5, 1.0), frameon=False,
               handletextpad=0.2, columnspacing=0.6)
    fig.tight_layout(w_pad=1.0)
    save(fig, f"fig2_coverage_width_{level}")


def fig_weekly(tag: str, m_sources=("official", "B"), level: int = 80) -> None:
    """Distribution of weekly coverage over all region-weeks in 2025: split vs ACI vs Reset-ACI."""
    from config import selected_bas
    rows = []
    for ba in selected_bas():
        f = pd.read_parquet(RESULTS_DIR / "intervals" / tag / f"{ba}.parquet")
        g = f[(f.index >= TEST_START) & (f.index.year == 2025) & f["y"].notna()]
        wk = week_id(g.index)
        for s in m_sources:
            for mm in ["M1", "M2", "M3"]:
                c = (g.y >= g[f"lo_{s}_{mm}_{level}"]) & (g.y <= g[f"hi_{s}_{mm}_{level}"])
                for w, v in c.groupby(wk).mean().items():
                    rows.append(dict(ba=ba, source=s, method=mm, week=w, cov=v))
    r = pd.DataFrame(rows)
    fig, axes = plt.subplots(1, len(m_sources), figsize=(COL_W, 1.8), sharey=True)
    style = {"M1": (0, (1, 1.2)), "M2": "-", "M3": (0, (4, 1.5))}
    for ax, s in zip(axes, m_sources):
        for mm in ["M1", "M2", "M3"]:
            v = np.sort(r[(r.source == s) & (r.method == mm)]["cov"].to_numpy())
            ax.plot(v, np.arange(1, len(v) + 1) / len(v), color=COLOR[s], linestyle=style[mm],
                    linewidth=1.2 if mm == "M2" else 1.0, label=MNAME[mm])
        ax.axvline(level / 100, color=INK2, linewidth=0.7, linestyle=(0, (3, 2)))
        ax.set_title(NAME[s], loc="left")
        ax.set_xlabel("Weekly coverage")
        ax.set_xlim(0.25, 0.85)
        ax.set_ylim(0, 0.6)
    axes[0].set_ylabel("Share of region-weeks\nat or below")
    axes[0].legend(frameon=False, loc="upper left")
    fig.tight_layout(w_pad=0.8)
    save(fig, f"fig3_weekly_coverage_{level}")


def fig_example(tag: str, ba: str = "ERCO", level: int = 80) -> None:
    """Bands in the highest-demand week of 2025 for one region: official+ACI vs hybrid+ACI."""
    f = pd.read_parquet(RESULTS_DIR / "intervals" / tag / f"{ba}.parquet")
    g = f[(f.index >= TEST_START) & (f.index.year == 2025) & f["y"].notna()]
    wk = week_id(g.index)
    peak_week = max(extreme_weeks(g), key=lambda w: g["y"][wk == w].max())
    w = g[wk == peak_week]
    fig, axes = plt.subplots(2, 1, figsize=(COL_W, 2.6), sharex=True, sharey=True)
    fig.subplots_adjust(right=0.7, hspace=0.35, top=0.86)
    for ax, s in zip(axes, ["official", "B"]):
        lo, hi = w[f"lo_{s}_M2_{level}"] / 1000, w[f"hi_{s}_M2_{level}"] / 1000
        ax.fill_between(w.index, lo, hi, color=COLOR[s], alpha=0.25, linewidth=0, label=f"{level}% band (ACI)")
        ax.plot(w.index, w[{"official": "official", "B": "B_q50"}[s]] / 1000, color=COLOR[s], linewidth=1.0,
                label=f"{NAME[s]} forecast")
        ax.plot(w.index, w.y / 1000, color=INK, linewidth=1.0, label="Actual demand")
        out = (w.y > w[f"hi_{s}_M2_{level}"]) | (w.y < w[f"lo_{s}_M2_{level}"])
        cov = 1 - out.mean()
        ax.scatter(w.index[out], w.y[out] / 1000, s=2.5, color=INK, zorder=4, label="Outside band")
        ax.set_title(f"{NAME[s]} + ACI ({cov:.0%} of hours inside)", loc="left", fontsize=7)
        ax.set_ylabel("GW")
        ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(1.0, 1.0), handlelength=1.2)
    axes[1].xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%b %d"))
    axes[1].tick_params(axis="x", labelrotation=0)
    for lab in axes[1].get_xticklabels()[1::2]:
        lab.set_visible(False)
    fig.suptitle(f"{ba}, peak-demand week of 2025", x=0.02, y=0.98, ha="left", fontsize=7.5)
    save(fig, f"fig4_example_{ba}")


def table_main(m: pd.DataFrame) -> None:
    order = [("official", "M1"), ("official", "M2"), ("official", "M3"), ("B", "M0"), ("B", "M1"), ("B", "M2"),
             ("B", "M3"), ("A", "M0"), ("A", "M2"), ("gbm", "M2"), ("naive", "M2")]
    g = m.groupby(["level", "source", "method"]).mean(numeric_only=True)
    lines = [r"\begin{tabular}{llrrrrr}", r"\toprule",
             r"Source & Method & Cov. & Normal & Extreme & Worst wk & Width \% \\", r"\midrule"]
    for lvl in (80, 90):
        lines.append(rf"\multicolumn{{7}}{{l}}{{\emph{{{lvl}\% target}}}} \\")
        for s, mm in order:
            if (lvl, s, mm) not in g.index:
                continue
            r = g.loc[(lvl, s, mm)]
            lines.append(f"{NAME[s]} & {MNAME[mm]} & {r.coverage:.3f} & {r.coverage_normal:.3f} & "
                         f"{r.coverage_extreme:.3f} & {r.worst_week:.3f} & {r.width_pct:.1f} \\\\")
        if lvl == 80:
            lines.append(r"\midrule")
    lines += [r"\bottomrule", r"\end{tabular}"]
    (RESULTS_DIR / "table_main.tex").write_text("\n".join(lines) + "\n")
    print("saved results/table_main.tex")


def main() -> int:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    tag = model_tag(sys.argv[1])
    m = pd.read_csv(RESULTS_DIR / f"metrics_{tag}.csv")
    p = pd.read_csv(RESULTS_DIR / f"point_{tag}.csv")
    fig_mase(p)
    fig_cov_width(m, 80)
    fig_weekly(tag)
    fig_example(tag)
    table_main(m)
    return 0


if __name__ == "__main__":
    sys.exit(main())
