"""Interval methods on top of a point forecast (or raw quantiles).

All methods are online and respect what is known at issue time: the band for every
hour of target day D is fixed at the issue time (D-1, ISSUE_HOUR_UTC), using only
residuals of hours that had ended by then.

Two one-sided bands are calibrated separately, each at miscoverage alpha/2, on the
signed residual r = y - point:
    upper = point + Q_{1 - a_up}(r in window),   lower = point + Q_{a_lo}(r in window)
so a biased forecast gets an asymmetric band.

    M0  raw model quantiles (Chronos only; 80% only, since Bolt's levels are 0.1..0.9)
    M1  split conformal: last CAL_WINDOW_HOURS residuals, fixed level
    M2  ACI (Gibbs & Candes 2021): level of each side updated hourly,
        a <- a + gamma * (alpha/2 - miss)
    M3  Reset-ACI (ours): M2 plus a CUSUM on the two-sided miss rate. On alarm, for
        `hold` hours the window shrinks to the last `short_window` residuals and gamma
        is multiplied by `boost`.
    M4  Local ACI (variant tried after M3 did not beat M2): ACI on residuals that are
        re-centred and re-scaled by the mean and mean-absolute deviation of the last
        `local_hours` residuals known at issue time. The band for day D is
        point + mu_D + sigma_D * Q(score), so it follows multi-day error regimes.
"""
from dataclasses import dataclass

import numpy as np


@dataclass
class ResetParams:
    gamma: float = 0.005          # ACI step size (per hour)
    k: float = 0.10               # CUSUM drift allowance above alpha
    h: float = 10.0               # CUSUM alarm threshold
    short_window: int = 24 * 7    # residuals kept after an alarm
    boost: float = 4.0            # gamma multiplier after an alarm
    hold: int = 48                # hours the reset lasts
    local_hours: int = 48         # "local" method: recent hours used for the centre/scale
    center: bool = True           # "local" method: subtract the recent mean residual


RESET_DEFAULT = ResetParams()


def _qlevel(r: np.ndarray, level: float) -> float:
    """Empirical quantile with the finite-sample (n+1) correction, level clipped to [0, 1]."""
    n = len(r)
    if n == 0:
        return np.nan
    lv = min(max(level, 0.0), 1.0)
    lv = min(1.0, lv * (n + 1) / n) if lv >= 0.5 else max(0.0, (lv * (n + 1) - 1) / n)
    return float(np.quantile(r, lv, method="higher" if lv >= 0.5 else "lower"))


def conformal_bands(times: np.ndarray, issue: np.ndarray, y: np.ndarray, point: np.ndarray,
                    alpha: float, window: int, method: str = "split",
                    params: ResetParams = RESET_DEFAULT) -> tuple[np.ndarray, np.ndarray, dict]:
    """Bands for one series.

    times, issue : int64 hour stamps (any monotone unit) of the target hour and its issue time;
                   rows sorted by time, with all hours of one target day sharing an issue time.
    method       : "split" (M1), "aci" (M2), "reset" (M3) or "local" (M4).
    Returns lower, upper and a dict with diagnostics (alarm times, alpha paths).
    """
    n = len(y)
    lower = np.full(n, np.nan)
    upper = np.full(n, np.nan)
    r = y - point
    ok = ~np.isnan(r)

    a_up = a_lo = alpha / 2
    s = 0.0                    # CUSUM statistic
    reset_until = -np.inf      # time until which the reset regime is active
    alarms, path = [], []

    # residuals become usable in time order; pointer into the sorted series
    resid_buf: list[float] = []
    raw_buf: list[float] = []  # raw residuals (for the local centre/scale)
    mu_row = np.zeros(n)
    sd_row = np.ones(n)
    used = 0                   # rows whose outcome has been folded into the state

    starts = np.flatnonzero(np.r_[True, issue[1:] != issue[:-1]])
    ends = np.r_[starts[1:], n]
    for a, b in zip(starts, ends):
        t_issue = issue[a]
        # fold in every hour whose outcome is known by the issue time
        while used < n and times[used] <= t_issue:
            if ok[used]:
                if method != "split" and not np.isnan(upper[used]):
                    miss_up = float(y[used] > upper[used])
                    miss_lo = float(y[used] < lower[used])
                    g = params.gamma
                    if method == "reset":
                        if times[used] <= reset_until:
                            g *= params.boost
                        s = max(0.0, s + (miss_up + miss_lo) - alpha - params.k)
                        if s > params.h:
                            alarms.append(times[used])
                            reset_until = times[used] + params.hold
                            s = 0.0
                    a_up += g * (alpha / 2 - miss_up)
                    a_lo += g * (alpha / 2 - miss_lo)
                raw_buf.append(r[used])
                resid_buf.append((r[used] - mu_row[used]) / sd_row[used] if method == "local" else r[used])
            used += 1
        w = window
        if method == "reset" and t_issue <= reset_until:
            w = min(window, params.short_window)
        recent = np.asarray(resid_buf[-w:])
        if len(recent) < 24:
            continue
        mu, sd = 0.0, 1.0
        if method == "local":
            loc = np.asarray(raw_buf[-params.local_hours:])
            mu = float(loc.mean()) if params.center else 0.0
            sd = max(float(np.abs(loc - mu).mean()), 1e-6)
            if len(raw_buf) >= w and np.mean(np.abs(raw_buf[-w:])) > 0:   # floor at 20% of window scale
                sd = max(sd, 0.2 * float(np.mean(np.abs(raw_buf[-w:]))))
            mu_row[a:b], sd_row[a:b] = mu, sd
        upper[a:b] = point[a:b] + mu + sd * _qlevel(recent, 1 - a_up)
        lower[a:b] = point[a:b] + mu + sd * _qlevel(recent, a_lo)
        path.append((t_issue, a_up, a_lo))
    return lower, upper, {"alarms": alarms, "alpha_path": path}


def raw_quantile_bands(q_lo: np.ndarray, q_hi: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """M0: the model's own quantiles, unchanged."""
    return q_lo.copy(), q_hi.copy()


def _synthetic_test() -> None:
    """Simulated demand with a heatwave level shift: prints coverage per method."""
    rng = np.random.default_rng(0)
    days, alpha = 400, 0.2
    t = np.arange(days * 24) + 24                       # hour stamps of targets
    issue = (t - 1) // 24 * 24 - 12                     # day D issued at D-1 12:00
    noise = rng.normal(0, 1, len(t))
    shift = np.where((t > 250 * 24) & (t < 280 * 24), 3.0, 0.0)   # 30-day heatwave
    y = 10 * np.sin(2 * np.pi * t / 24) + noise + shift
    point = 10 * np.sin(2 * np.pi * t / 24)
    test = t > 100 * 24
    heat = (t > 250 * 24) & (t < 280 * 24)
    for m in ["split", "aci", "reset", "local"]:
        lo, hi, info = conformal_bands(t, issue, y, point, alpha, 24 * 56, m)
        cov = (y >= lo) & (y <= hi)
        print(f"{m:6s} coverage {cov[test].mean():.3f}  heatwave {cov[heat].mean():.3f}  "
              f"width {np.mean((hi - lo)[test]):.2f}  "
              f"alarms {len(info['alarms'])}")


if __name__ == "__main__":
    _synthetic_test()
