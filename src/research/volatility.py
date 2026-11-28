"""HAR volatility model for the next 30 minutes (research; HAR with the ATR range measure as an extra input).

Today the bot sizes stop/target from ATR(14) on M1 x sqrt(30). A HAR model forecasts the next-30-minute
realised variance from the realised variance of the last 30 minutes, 4 hours and 1 day, plus the usual
level of that hour of the day (gold and indices are much busier at the London/New York opens).
Everything a forecast uses is known at the bar open; returns across market closes are dropped.
"""
from __future__ import annotations
import math

import numpy as np
import pandas as pd

from .. import indicators as ind

MINUTE = 60_000_000_000
EPS = 1e-12
WINDOWS = (30, 240, 1440)


def build(m1: pd.DataFrame, horizon: int = 30) -> dict:
    """Per M1 bar: past realised variances, the ATR proxy (all known at the open) and the future 30-minute variance."""
    times = m1.index.tz_convert(None).to_numpy().astype('datetime64[ns]').astype(np.int64)
    close = m1['close'].to_numpy(dtype=float); n = len(close)
    r = np.zeros(n); r[1:] = np.diff(np.log(close))
    r[1:][np.diff(times) > 5 * MINUTE] = 0.0                         # no jump across a market close
    cs = np.concatenate([[0.0], np.cumsum(r * r)])
    idx = np.arange(n)
    past = {}
    for w in WINDOWS:
        values = cs[idx] - cs[np.maximum(idx - w, 0)]
        values[idx < w] = np.nan
        past[w] = values
    end = np.minimum(idx + horizon, n)
    future = cs[end] - cs[idx]
    span_ok = np.zeros(n, dtype=bool)
    ok = idx + horizon < n
    span_ok[ok] = times[idx[ok] + horizon] - times[idx[ok]] <= (horizon + 5) * MINUTE
    future[~span_ok] = np.nan
    atr = ind.atr(m1, 14).shift(1).to_numpy()
    prev_close = np.r_[np.nan, close[:-1]]
    atr_rel2 = (atr / prev_close) ** 2
    stamp = pd.to_datetime(times)
    bucket = stamp.hour.to_numpy().astype(np.int16)        # hour of the day (UTC): pooled over weekdays, robust with few years
    return {'times': times, 'close': close, 'past': past, 'future': future, 'atr_rel2': atr_rel2, 'bucket': bucket}


def _log(v): return np.log(np.maximum(v, EPS))


def design(data: dict, seasonal: dict | None) -> tuple[np.ndarray, np.ndarray]:
    # Close-to-close variances of three horizons plus the range-based ATR (more efficient on bars with long wicks).
    cols = [np.ones(len(data['times']))] + [_log(data['past'][w]) for w in WINDOWS] + [_log(data['atr_rel2'])]
    if seasonal is not None:
        table = np.full(24, np.nan)
        for k, v in seasonal.items(): table[int(k)] = v
        fill = np.nanmean(table) if np.isfinite(table).any() else 0.0
        cols.append(np.nan_to_num(table[data['bucket']], nan=fill))
    return np.column_stack(cols), _log(data['future'])


def fit(data: dict, mask: np.ndarray, step: int = 5) -> dict:
    """OLS of log future variance on log past variances + hour-of-week level, on sampled training bars."""
    usable = mask & np.isfinite(data['future']) & np.isfinite(data['past'][WINDOWS[-1]]) & (data['future'] > 0) & np.isfinite(data['atr_rel2'])
    rows = np.flatnonzero(usable)[::step]
    y_all = _log(data['future'])
    seasonal = pd.Series(y_all[rows]).groupby(data['bucket'][rows]).mean().to_dict()
    X, y = design(data, seasonal)
    beta, *_ = np.linalg.lstsq(X[rows], y[rows], rcond=None)
    resid = y[rows] - X[rows] @ beta
    # Baseline with the same freedom: scale of the ATR proxy fitted on the same rows.
    A = np.column_stack([np.ones(len(rows)), _log(data['atr_rel2'][rows])])
    ok = np.isfinite(A).all(1)
    alpha, *_ = np.linalg.lstsq(A[ok], y[rows][ok], rcond=None)
    return {'beta': [float(b) for b in beta], 'seasonal': {int(k): float(v) for k, v in seasonal.items()},
            'resid_var': float(resid.var()), 'atr_alpha': [float(a) for a in alpha], 'train_rows': int(len(rows))}


def predict_log(model: dict, data: dict) -> np.ndarray:
    X, _ = design(data, model['seasonal'])
    return X @ np.asarray(model['beta'])


def predict_log_atr(model: dict, data: dict) -> np.ndarray:
    a = model['atr_alpha']
    return a[0] + a[1] * _log(data['atr_rel2'])


def evaluate(model: dict, data: dict, mask: np.ndarray, step: int = 15) -> dict:
    """Accuracy on the given (test) bars: error of log variance; R2 against the plain average."""
    usable = mask & np.isfinite(data['future']) & np.isfinite(data['past'][WINDOWS[-1]]) & (data['future'] > 0) & np.isfinite(data['atr_rel2'])
    rows = np.flatnonzero(usable)[::step]
    y = _log(data['future'][rows]); har = predict_log(model, data)[rows]; atr = predict_log_atr(model, data)[rows]
    base = ((y - y.mean()) ** 2).mean()
    out = {'rows': int(len(rows))}
    for name, p in (('har', har), ('atr', atr)):
        mse = float(((y - p) ** 2).mean())
        out[name] = {'mse_log': mse, 'r2': float(1 - mse / base) if base > 0 else None,
                     'corr': float(np.corrcoef(y, p)[0, 1]) if len(rows) > 2 else None}
    out['har_better'] = out['har']['mse_log'] < out['atr']['mse_log']
    out['improvement'] = float(1 - out['har']['mse_log'] / out['atr']['mse_log']) if out['atr']['mse_log'] > 0 else None
    return out


def sigma_price(model: dict, data: dict) -> np.ndarray:
    """Forecast standard deviation of the next 30 minutes, in price (lognormal bias corrected)."""
    prev_close = np.r_[np.nan, data['close'][:-1]]                     # known at the open, like everything else
    return prev_close * np.sqrt(np.exp(predict_log(model, data) + 0.5 * model['resid_var']))
