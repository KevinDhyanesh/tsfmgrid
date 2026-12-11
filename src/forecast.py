"""Day-ahead forecasts for every selected BA.

Writes results/forecasts/<model_tag>/<BA>.parquet with one row per target hour:
    y          actual demand (clean)
    official   the BA's own day-ahead forecast
    naive      seasonal naive: demand at the same hour one week earlier
    A_q10..A_q90   Chronos forecasting demand directly (job A)
    B_q10..B_q90   hybrid: official + Chronos forecast of the official forecast's error (job B)
    issue_time     when the forecast was made (data up to this hour was used)

Usage:
    python src/forecast.py amazon/chronos-bolt-small     # needs torch + chronos-forecasting
    python src/forecast.py dummy                         # no model: plumbing test only
Options: --device cuda|cpu (default: cuda if available), --batch 256, --bas PJM MISO ...
"""
import argparse
import sys
import time

import numpy as np
import pandas as pd

from config import (CLEAN_DIR, CONTEXT_HOURS, FC_END, FC_START, ISSUE_HOUR_UTC,
                    QUANTILES, RESULTS_DIR, selected_bas)

H_DAY = 24
QCOLS = [f"q{int(round(q * 100))}" for q in QUANTILES]


def model_tag(name: str) -> str:
    return name.split("/")[-1]


def target_days() -> pd.DatetimeIndex:
    return pd.date_range(FC_START, FC_END, freq="D", tz="UTC")


def build_windows(series: pd.Series, days: pd.DatetimeIndex) -> tuple[np.ndarray, int]:
    """Context windows ending at each issue time, left-padded with NaN.

    Returns (contexts [n_days, CONTEXT_HOURS], prediction_length). The forecast for
    day D covers the hours ending D 01:00 .. D+1 00:00; the issue time is D-1 ISSUE_HOUR_UTC.
    """
    s = series.astype("float32")
    pos = s.index.get_indexer(days - pd.Timedelta(days=1) + pd.Timedelta(hours=ISSUE_HOUR_UTC))
    if (pos < 0).any():
        raise ValueError("issue time outside the clean series; check FC_START / FC_END")
    vals = s.to_numpy()
    ctx = np.full((len(days), CONTEXT_HOURS), np.nan, dtype="float32")
    for i, p in enumerate(pos):
        w = vals[max(0, p + 1 - CONTEXT_HOURS): p + 1]
        ctx[i, CONTEXT_HOURS - len(w):] = w
    lead = (24 - ISSUE_HOUR_UTC) + 24   # steps from issue+1h up to D+1 00:00
    return ctx, lead


class DummyModel:
    """Stands in for Chronos so the pipeline can be tested without a GPU or downloads.
    Point = value 168 h before each step (seasonal naive); quantiles from recent weekly errors."""

    def predict_quantiles(self, ctx: np.ndarray, lead: int) -> np.ndarray:
        n = ctx.shape[0]
        out = np.empty((n, lead, len(QUANTILES)), dtype="float32")
        hist = ctx[:, -24 * 28:]
        diffs = hist[:, 168:] - hist[:, :-168]
        qs = np.nanquantile(diffs, QUANTILES, axis=1).T            # [n, nq]
        for h in range(lead):
            base = ctx[:, CONTEXT_HOURS - 168 + h] if h < 168 else ctx[:, -1]
            out[:, h, :] = base[:, None] + qs
        return out


class ChronosModel:
    def __init__(self, name: str, device: str, batch: int):
        import torch
        from chronos import BaseChronosPipeline
        self.torch = torch
        self.pipe = BaseChronosPipeline.from_pretrained(name, device_map=device)
        self.batch = batch

    def predict_quantiles(self, ctx: np.ndarray, lead: int) -> np.ndarray:
        outs = []
        for i in range(0, len(ctx), self.batch):
            x = self.torch.tensor(ctx[i:i + self.batch])
            q, _ = self.pipe.predict_quantiles(x, prediction_length=lead, quantile_levels=QUANTILES)
            outs.append(q.float().cpu().numpy())                       # [b, lead, nq]
        return np.concatenate(outs)


def forecast_ba(ba: str, model, days: pd.DatetimeIndex) -> pd.DataFrame:
    d = pd.read_parquet(CLEAN_DIR / f"{ba}.parquet")
    y, fc = d["y"], d["fc"]

    ctx_a, lead = build_windows(y, days)
    ctx_b, _ = build_windows(y - fc, days)          # official forecast error, known up to issue time
    qa = model.predict_quantiles(ctx_a, lead)[:, -H_DAY:, :]   # keep day D only
    qb = model.predict_quantiles(ctx_b, lead)[:, -H_DAY:, :]

    offsets = pd.to_timedelta(np.tile(np.arange(1, H_DAY + 1), len(days)), unit="h")
    times = pd.DatetimeIndex(days.repeat(H_DAY) + offsets, name="time")
    out = pd.DataFrame(index=times)
    out["issue_time"] = np.repeat(days - pd.Timedelta(days=1) + pd.Timedelta(hours=ISSUE_HOUR_UTC), H_DAY)
    out["y"] = y.reindex(times).to_numpy()
    out["official"] = fc.reindex(times).to_numpy()
    out["naive"] = y.reindex(times - pd.Timedelta(hours=168)).to_numpy()
    qa = qa.reshape(-1, len(QUANTILES))
    qb = qb.reshape(-1, len(QUANTILES))
    for j, c in enumerate(QCOLS):
        out[f"A_{c}"] = qa[:, j]
        out[f"B_{c}"] = out["official"].to_numpy() + qb[:, j]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("model", help="Hugging Face id such as amazon/chronos-bolt-small, or 'dummy'")
    ap.add_argument("--device", default=None)
    ap.add_argument("--batch", type=int, default=256)
    ap.add_argument("--bas", nargs="*", default=None)
    args = ap.parse_args()

    if args.model == "dummy":
        model = DummyModel()
    else:
        import torch
        device = args.device or ("cuda" if torch.cuda.is_available() else "cpu")
        print(f"loading {args.model} on {device}")
        model = ChronosModel(args.model, device, args.batch)

    out_dir = RESULTS_DIR / "forecasts" / model_tag(args.model)
    out_dir.mkdir(parents=True, exist_ok=True)
    days = target_days()
    for ba in args.bas or selected_bas():
        t0 = time.time()
        f = forecast_ba(ba, model, days)
        f.to_parquet(out_dir / f"{ba}.parquet")
        both = f[["y", "A_q50", "B_q50", "official"]].dropna()
        mape = lambda c: 100 * ((both[c] - both.y).abs() / both.y).mean()
        print(f"{ba}: {len(f):,} hours in {time.time() - t0:.0f}s | MAPE official {mape('official'):.2f}% "
              f"A {mape('A_q50'):.2f}% hybrid {mape('B_q50'):.2f}%")
    print(f"saved to {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
