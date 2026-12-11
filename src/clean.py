"""Clean EIA-930 BALANCE files into one hourly parquet per BA.

Reads every data/raw/EIA930_BALANCE_*.csv and writes data/clean/<BA>.parquet with a
UTC hourly index and these columns:
    y        demand target: EIA "Adjusted" demand, falling back to reported demand
    y_raw    demand as reported by the BA
    fc       the BA's day-ahead demand forecast (after any hour-shift correction)
    flag_adj      y came from EIA's adjustment/imputation, not the BA's own number
    flag_outlier  value was removed as an outlier (then possibly filled)
    flag_filled   value was linearly interpolated across a gap of <= MAX_FILL hours
Every correction is logged in results/data_corrections.md.

Usage: python src/clean.py
"""
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from config import (CANDIDATE_BAS, CLEAN_DIR, MAX_ABS_BIAS_PCT, MAX_YEAR_MAPE_PCT, MIN_PCT_BOTH, N_BAS, SELECTED_FILE, COL_BA, COL_DEMAND, COL_DEMAND_ADJ, COL_FC,
                    COL_UTC, RAW_DIR, RESULTS_DIR)

MAX_FILL = 3            # hours; longer gaps stay NaN
OUTLIER_LO, OUTLIER_HI = 0.3, 2.5   # allowed range as a multiple of the 7-day rolling median
MAX_LAG = 3             # hours searched by the forecast/demand alignment check
MIN_CORR_GAIN = 0.01    # a monthly lag is applied only if it raises correlation by this much
MIN_MONTH_HOURS = 24 * 14  # months with fewer paired hours are not checked

USECOLS = [COL_BA, COL_UTC, COL_FC, COL_DEMAND, COL_DEMAND_ADJ]


def read_raw() -> pd.DataFrame:
    files = sorted(RAW_DIR.glob("EIA930_BALANCE_*.csv"))
    if not files:
        sys.exit(f"No EIA930_BALANCE_*.csv files in {RAW_DIR}. Run download.py or copy them there.")
    parts = []
    for f in files:
        header = pd.read_csv(f, nrows=0).columns
        missing = [c for c in USECOLS if c not in header]
        if missing:
            sys.exit(f"{f.name}: columns {missing} not found. Edit COL_* in config.py.\n"
                     f"Columns present: {list(header)}")
        df = pd.read_csv(f, usecols=USECOLS, thousands=",", low_memory=False)
        df = df[df[COL_BA].isin(CANDIDATE_BAS)]
        df["time"] = pd.to_datetime(df[COL_UTC], format="%m/%d/%Y %I:%M:%S %p", utc=True)
        df["source_file"] = f.name
        parts.append(df.drop(columns=[COL_UTC]))
        print(f"read {f.name}: {len(df):,} rows for the selected BAs")
    return pd.concat(parts, ignore_index=True)


def remove_outliers(s: pd.Series) -> tuple[pd.Series, pd.Series]:
    med = s.rolling(24 * 7, center=True, min_periods=24).median()
    bad = s.notna() & ((s <= 0) | (s < OUTLIER_LO * med) | (s > OUTLIER_HI * med))
    return s.mask(bad), bad


def fill_short_gaps(s: pd.Series) -> tuple[pd.Series, pd.Series]:
    filled = s.interpolate(method="linear", limit=MAX_FILL, limit_area="inside")
    # interpolate(limit=) also partly fills long gaps; undo that.
    na = s.isna()
    run_id = (~na).cumsum()
    run_len = na.groupby(run_id).transform("sum")
    filled = filled.mask(na & (run_len > MAX_FILL))
    return filled, na & filled.notna()


def align_forecast(ba: str, y: pd.Series, fc: pd.Series, log: list, lag_rows: list) -> pd.Series:
    """Check each calendar month for an hour offset between forecast and demand and fix it."""
    out = fc.copy()
    months = y.index.tz_localize(None).to_period("M")
    for month, idx in y.groupby(months).groups.items():
        ym = y.loc[idx]
        if (ym.notna() & fc.loc[idx].notna()).sum() < MIN_MONTH_HOURS:
            continue
        corrs = {j: ym.corr(fc.shift(-j).loc[idx]) for j in range(-MAX_LAG, MAX_LAG + 1)}
        k = max(corrs, key=lambda j: -np.inf if pd.isna(corrs[j]) else corrs[j])
        c_best, c0 = corrs[k], corrs[0]
        applied = k != 0 and pd.notna(c0) and (c_best - c0) >= MIN_CORR_GAIN
        lag_rows.append(dict(ba=ba, month=str(month), best_lag_h=k, corr_lag0=c0,
                             corr_best=c_best, applied=applied))
        if applied:
            out.loc[idx] = fc.shift(-k).loc[idx]
    runs = [r for r in lag_rows if r["ba"] == ba and r["applied"]]
    if runs:
        months = ", ".join(f"{r['month']} ({r['best_lag_h']:+d} h)" for r in runs)
        log.append(f"- **{ba}**: forecast shifted to line up with demand in {len(runs)} month(s): {months}. "
                   f"fc[t] := fc[t + lag]. Demand timestamps were left unchanged.")
    return out


def clean_ba(ba: str, df: pd.DataFrame, log: list, lag_rows: list) -> pd.DataFrame | None:
    d = df[df[COL_BA] == ba].sort_values(["time", "source_file"])
    dups = d.duplicated("time", keep="last").sum()
    d = d.drop_duplicates("time", keep="last").set_index("time")
    if d.empty:
        log.append(f"- **{ba}**: no rows found, BA skipped.")
        return None
    idx = pd.date_range(d.index.min(), d.index.max(), freq="h", tz="UTC")
    d = d.reindex(idx)
    if dups:
        log.append(f"- **{ba}**: {dups} duplicate timestamps dropped (kept the later file).")

    y_raw = d[COL_DEMAND].astype(float)
    y_adj = d[COL_DEMAND_ADJ].astype(float)
    y = y_adj.fillna(y_raw)
    flag_adj = y_adj.notna() & (y_raw.isna() | (y_adj != y_raw))
    fc = d[COL_FC].astype(float)

    y, out_y = remove_outliers(y)
    fc, out_fc = remove_outliers(fc)
    fc = align_forecast(ba, y, fc, log, lag_rows)
    y, fill_y = fill_short_gaps(y)
    fc, fill_fc = fill_short_gaps(fc)

    n = len(idx)
    msgs = []
    if out_y.sum() or out_fc.sum():
        msgs.append(f"{int(out_y.sum())} demand and {int(out_fc.sum())} forecast outliers removed")
    if fill_y.sum() or fill_fc.sum():
        msgs.append(f"{int(fill_y.sum())} demand and {int(fill_fc.sum())} forecast hours interpolated (gaps <= {MAX_FILL} h)")
    if msgs:
        log.append(f"- **{ba}**: " + "; ".join(msgs) + f" out of {n:,} hours.")

    return pd.DataFrame({
        "y": y, "y_raw": y_raw, "fc": fc,
        "flag_adj": flag_adj, "flag_outlier": out_y | out_fc, "flag_filled": fill_y | fill_fc,
    }, index=pd.DatetimeIndex(idx, name="time"))


def main() -> int:
    raw = read_raw()
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    log, lag_rows, summary = [], [], []
    for ba in CANDIDATE_BAS:
        out = clean_ba(ba, raw, log, lag_rows)
        if out is None:
            continue
        out.to_parquet(CLEAN_DIR / f"{ba}.parquet")
        both = out["y"].notna() & out["fc"].notna()
        full = both & (out.index.year <= 2025)
        rel = ((out["fc"] - out["y"]) / out["y"])[full] * 100
        yearly_bias = rel.groupby(rel.index.year).mean()
        yearly_mape = rel.abs().groupby(rel.index.year).mean()
        summary.append(dict(
            ba=ba, start=out.index.min(), end=out.index.max(), hours=len(out),
            pct_y=100 * out["y"].notna().mean(), pct_fc=100 * out["fc"].notna().mean(),
            pct_both=100 * both.mean(), pct_adj=100 * out["flag_adj"].mean(),
            mean_mw=out["y"].mean(),
            fc_mape_pct=100 * ((out["fc"] - out["y"]).abs() / out["y"])[both].mean(),
            fc_bias_pct=100 * ((out["fc"] - out["y"]) / out["y"])[both].mean(),
            worst_year_bias_pct=yearly_bias.abs().max(),
            worst_year_mape_pct=yearly_mape.max(),
            worst_year=int(yearly_mape.idxmax()),
        ))
    summ = pd.DataFrame(summary)
    num = summ.select_dtypes("number").columns
    summ[num] = summ[num].round(2)
    summ["passes"] = ((summ.pct_both >= MIN_PCT_BOTH)
                      & (summ.worst_year_bias_pct <= MAX_ABS_BIAS_PCT)
                      & (summ.worst_year_mape_pct <= MAX_YEAR_MAPE_PCT))
    chosen = summ[summ.passes].sort_values("mean_mw", ascending=False).ba.head(N_BAS).tolist()
    summ["selected"] = summ.ba.isin(chosen)
    SELECTED_FILE.write_text("\n".join(chosen) + "\n")
    for _, r in summ[~summ.passes].iterrows():
        log.append(f"- **{r.ba}**: excluded (forecast on {r.pct_both:.1f}% of hours; worst-year |bias| "
                   f"{r.worst_year_bias_pct:.1f}%, worst-year MAPE {r.worst_year_mape_pct:.1f}% in {r.worst_year}).")
    summ.to_csv(RESULTS_DIR / "clean_summary.csv", index=False)
    pd.DataFrame(lag_rows).round(4).to_csv(RESULTS_DIR / "lag_check.csv", index=False)

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    files = sorted(raw["source_file"].unique())
    text = [f"# Data corrections\n", f"Generated by `src/clean.py` on {stamp} from {len(files)} file(s): "
            f"{files[0]} to {files[-1]}.\n",
            "Demand target `y` = EIA *Adjusted* demand, falling back to reported demand. "
            "Times are UTC, end of hour.\n",
            "Hour-alignment check: per BA and month, the lag (-3..+3 h) maximising corr(demand, forecast) "
            f"is in `results/lag_check.csv`; a lag is applied when it raises correlation by >= {MIN_CORR_GAIN}.\n",
            "## Corrections\n", *(log or ["- None."])]
    (RESULTS_DIR / "data_corrections.md").write_text("\n".join(text) + "\n")
    print(summ.to_string(index=False))
    print(f"\nselected {len(chosen)} BAs: {' '.join(chosen)}")
    print(f"wrote {len(summ)} BA files to {CLEAN_DIR}; log in results/data_corrections.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
