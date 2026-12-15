import numpy as np
import pandas as pd

from config import CONTEXT_HOURS, ISSUE_HOUR_UTC, QUANTILES
from forecast import DummyModel, build_windows, model_tag


def test_model_tag():
    assert model_tag("amazon/chronos-bolt-small") == "chronos-bolt-small"
    assert model_tag("dummy") == "dummy"


def _hourly(start="2023-01-01", days=200):
    idx = pd.date_range(start, periods=days * 24, freq="h", tz="UTC")
    return pd.Series(np.arange(len(idx), dtype=float), index=idx)


def test_build_windows_ends_at_issue_time():
    s = _hourly()
    days = pd.date_range("2023-06-01", periods=3, freq="D", tz="UTC")
    ctx, lead = build_windows(s, days)
    assert ctx.shape == (3, CONTEXT_HOURS)
    assert lead == (24 - ISSUE_HOUR_UTC) + 24
    for i, d in enumerate(days):
        issue = d - pd.Timedelta(days=1) + pd.Timedelta(hours=ISSUE_HOUR_UTC)
        assert ctx[i, -1] == s[issue]              # last context value = issue hour, nothing later


def test_build_windows_left_pads_short_history():
    s = _hourly(days=30)
    days = pd.date_range("2023-01-20", periods=1, freq="D", tz="UTC")
    ctx, _ = build_windows(s, days)
    assert np.isnan(ctx[0, 0]) and not np.isnan(ctx[0, -1])


def test_build_windows_rejects_days_outside_series():
    s = _hourly(days=10)
    days = pd.date_range("2024-01-01", periods=1, freq="D", tz="UTC")
    try:
        build_windows(s, days)
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_dummy_model_shape_and_monotone_quantiles():
    rng = np.random.default_rng(0)
    ctx = rng.normal(100, 5, (4, CONTEXT_HOURS)).astype("float32")
    out = DummyModel().predict_quantiles(ctx, 36)
    assert out.shape == (4, 36, len(QUANTILES))
    assert np.all(np.diff(out, axis=2) >= 0)
