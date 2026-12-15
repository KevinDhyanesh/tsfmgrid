import numpy as np
import pytest

from conformal import ResetParams, _qlevel, conformal_bands, raw_quantile_bands

METHODS = ["split", "aci", "reset", "local"]


def _series(days=200, bias=0.0, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(days * 24) + 24                  # target hour stamps
    issue = (t - 1) // 24 * 24 - 12                # day D issued at D-1 12:00
    point = 10 * np.sin(2 * np.pi * t / 24)
    y = point + bias + rng.normal(0, 1, len(t))
    return t, issue, y, point


def test_qlevel_empty_and_bounds():
    assert np.isnan(_qlevel(np.array([]), 0.9))
    r = np.arange(100, dtype=float)
    assert _qlevel(r, 1.5) == r.max()              # level clipped to 1
    assert _qlevel(r, -0.5) == r.min()             # level clipped to 0
    assert _qlevel(r, 0.9) >= np.quantile(r, 0.9)  # (n+1) correction is conservative


@pytest.mark.parametrize("method", METHODS)
def test_coverage_near_target_on_stationary_noise(method):
    t, issue, y, point = _series()
    lo, hi, _ = conformal_bands(t, issue, y, point, 0.2, 24 * 28, method)
    ok = ~np.isnan(lo)
    cov = ((y >= lo) & (y <= hi))[ok].mean()
    assert 0.75 <= cov <= 0.86


@pytest.mark.parametrize("method", METHODS)
def test_bands_are_ordered_and_constant_within_issue(method):
    t, issue, y, point = _series(days=60)
    lo, hi, _ = conformal_bands(t, issue, y, point, 0.2, 24 * 28, method)
    ok = ~np.isnan(lo)
    assert ok.any()
    assert np.all(hi[ok] >= lo[ok])
    # the band offset (band - point) is fixed for all hours sharing an issue time
    for iss in np.unique(issue[ok])[:10]:
        m = issue == iss
        assert np.ptp((hi - point)[m]) < 1e-9


@pytest.mark.parametrize("method", METHODS)
def test_no_lookahead(method):
    """Changing outcomes after an issue time must not change bands issued at or before it."""
    t, issue, y, point = _series(days=80)
    lo, hi, _ = conformal_bands(t, issue, y, point, 0.2, 24 * 28, method)
    cut = issue[40 * 24]                           # an issue time in the middle
    y2 = y.copy()
    y2[t > cut] += 50.0                            # wreck every outcome not yet known
    lo2, hi2, _ = conformal_bands(t, issue, y2, point, 0.2, 24 * 28, method)
    m = issue <= cut
    np.testing.assert_array_equal(lo[m], lo2[m])
    np.testing.assert_array_equal(hi[m], hi2[m])


def test_biased_forecast_gets_asymmetric_band():
    t, issue, y, point = _series(bias=3.0)
    lo, hi, _ = conformal_bands(t, issue, y, point, 0.2, 24 * 28, "split")
    ok = ~np.isnan(lo)
    assert np.mean((hi - point)[ok]) > 2 * np.mean((point - lo)[ok].clip(min=1e-9))


def test_reset_alarms_on_level_shift():
    t, issue, y, point = _series(days=200)
    y = y + np.where(t > 120 * 24, 4.0, 0.0)       # sudden lasting shift
    _, _, info = conformal_bands(t, issue, y, point, 0.2, 24 * 56, "reset", ResetParams(h=5.0))
    assert any(a > 120 * 24 for a in info["alarms"])


def test_needs_a_day_of_residuals_before_first_band():
    t, issue, y, point = _series(days=10)
    lo, _, _ = conformal_bands(t, issue, y, point, 0.2, 24 * 28, "split")
    assert np.isnan(lo[:24]).all()


def test_raw_quantile_bands_copy():
    a, b = np.array([1.0, 2.0]), np.array([3.0, 4.0])
    lo, hi = raw_quantile_bands(a, b)
    lo[0] = 99
    assert a[0] == 1.0 and hi.tolist() == [3.0, 4.0]
