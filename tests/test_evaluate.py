import numpy as np
import pandas as pd

from evaluate import N_EXTREME, extreme_weeks, week_id


def test_week_id_uses_iso_year():
    idx = pd.DatetimeIndex(["2024-12-30", "2025-01-05", "2025-01-06"], tz="UTC")
    assert week_id(idx).tolist() == [202501, 202501, 202502]


def test_extreme_weeks_picks_highest_peaks_and_skips_partial_weeks():
    idx = pd.date_range("2025-01-06", periods=24 * 7 * 20, freq="h", tz="UTC")   # 20 full ISO weeks
    y = pd.Series(100.0, index=idx)
    wk = week_id(idx)
    hot = sorted(set(wk))[-N_EXTREME:]
    for i, w in enumerate(hot):
        y[wk == w] = 200.0 + i
    g = pd.DataFrame({"y": y})
    # a partial week with a huge peak must be ignored
    extra = pd.DataFrame({"y": [1e6] * 24},
                         index=pd.date_range(idx[-1] + pd.Timedelta(hours=1), periods=24, freq="h"))
    g = pd.concat([g, extra])
    assert extreme_weeks(g) == set(hot)
    assert len(extreme_weeks(g)) == N_EXTREME
    assert np.isin(hot, wk).all()
