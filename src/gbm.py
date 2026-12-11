"""From-scratch baseline: one LightGBM model per BA, trained only on data before FC_START.

Same day-ahead setup as forecast.py: the forecast for each hour t of target day D may use
only demand up to the issue time (D-1 ISSUE_HOUR_UTC). Features, all known at issue time:
    lag48, lag72, lag168, lag336   demand at t-48h ... t-2 weeks (all <= issue time)
    last_issue                     demand at the issue hour
    mean24_issue, max24_issue      mean / max demand over the 24 h up to the issue hour
    hour, dow, month, doy, is_weekend, is_holiday   (calendar in UTC; US federal holidays)
No weather and no official forecast: this is a pure demand-history model.

Writes results/forecasts/gbm/<BA>.parquet with columns issue_time, y, official, naive, gbm
over the same target hours as forecast.py.
Usage: python src/gbm.py
"""
import sys

import lightgbm as lgb
import numpy as np
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

from config import CLEAN_DIR, FC_START, ISSUE_HOUR_UTC, RESULTS_DIR, selected_bas
from forecast import target_days

PARAMS = dict(objective="regression", learning_rate=0.05, num_leaves=63, min_data_in_leaf=50,
              feature_fraction=0.9, bagging_fraction=0.8, bagging_freq=1, verbose=-1, seed=0)
N_ROUNDS = 600
FEATURES = ["lag48", "lag72", "lag168", "lag336", "last_issue", "mean24_issue", "max24_issue",
            "hour", "dow", "month", "doy", "is_weekend", "is_holiday"]


def features(y: pd.Series) -> pd.DataFrame:
    """One row per hour t, using only data known at the issue time for t's target day."""
    idx = y.index
    # target day D of hour t: hours ending D 01:00 .. D+1 00:00 -> D = (t - 1h).floor('D')
    day = (idx - pd.Timedelta(hours=1)).floor("D")
    issue = day - pd.Timedelta(days=1) + pd.Timedelta(hours=ISSUE_HOUR_UTC)
    roll_mean = y.rolling(24, min_periods=18).mean()
    roll_max = y.rolling(24, min_periods=18).max()
    X = pd.DataFrame(index=idx)
    for h in (48, 72, 168, 336):
        X[f"lag{h}"] = y.reindex(idx - pd.Timedelta(hours=h)).to_numpy()
    X["last_issue"] = y.reindex(issue).to_numpy()
    X["mean24_issue"] = roll_mean.reindex(issue).to_numpy()
    X["max24_issue"] = roll_max.reindex(issue).to_numpy()
    X["hour"], X["dow"], X["month"], X["doy"] = idx.hour, idx.dayofweek, idx.month, idx.dayofyear
    X["is_weekend"] = (idx.dayofweek >= 5).astype(int)
    hol = USFederalHolidayCalendar().holidays(idx.min().tz_localize(None), idx.max().tz_localize(None))
    X["is_holiday"] = idx.tz_localize(None).normalize().isin(hol).astype(int)
    assert (idx - pd.Timedelta(hours=48) <= issue).all()   # every lag is known at issue time
    return X


def main() -> int:
    out_dir = RESULTS_DIR / "forecasts" / "gbm"
    out_dir.mkdir(parents=True, exist_ok=True)
    days = target_days()
    offsets = pd.to_timedelta(np.tile(np.arange(1, 25), len(days)), unit="h")
    times = pd.DatetimeIndex(days.repeat(24) + offsets, name="time")
    for ba in selected_bas():
        d = pd.read_parquet(CLEAN_DIR / f"{ba}.parquet")
        y = d["y"]
        X = features(y)
        train = (X.index < pd.Timestamp(FC_START, tz="UTC")) & y.notna() & X["lag336"].notna()
        model = lgb.train(PARAMS, lgb.Dataset(X.loc[train, FEATURES], y[train]), N_ROUNDS)
        Xt = X.reindex(times)
        out = pd.DataFrame(index=times)
        out["issue_time"] = np.repeat(days - pd.Timedelta(days=1) + pd.Timedelta(hours=ISSUE_HOUR_UTC), 24)
        out["y"] = y.reindex(times).to_numpy()
        out["official"] = d["fc"].reindex(times).to_numpy()
        out["naive"] = Xt["lag168"].to_numpy()
        out["gbm"] = model.predict(Xt[FEATURES])
        out.to_parquet(out_dir / f"{ba}.parquet")
        both = out.dropna()
        mape = lambda c: 100 * ((both[c] - both.y).abs() / both.y).mean()
        print(f"{ba}: trained on {int(train.sum()):,} h | 2023H2-2025 MAPE official {mape('official'):.2f}% "
              f"gbm {mape('gbm'):.2f}% naive {mape('naive'):.2f}%")
    print(f"saved to {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
