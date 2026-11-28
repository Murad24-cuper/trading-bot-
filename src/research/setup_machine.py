"""Chart-reading time machine: every classic setup, judged by what happened after similar charts.

For each symbol:
1. All setups of research/setups.py are found on closed M15 bars; entry is the next M1 open.
2. Every occurrence is played forward on the real M1 path for a small grid of exits
   (stop = k x M15 ATR, target = ratio x stop, time limit), with spread and slippage.
3. Walk-forward, year by year, using ONLY earlier years:
   - the exit of each setup x direction is the one that was best before that year;
   - for each new occurrence the time machine looks up the most similar past occurrences of the
     same setup (chart shape, trend, ADX, volatility, hour, distance to the day's high/low) and
     takes the trade only when their average result after costs was clearly positive.
   The result of those trades in the year that follows is the honest answer.

Costs: spread is the median spread of the LAST 365 days by hour of day (what the broker charges
now), applied to every year, so old data with a different spread source does not distort the
result; times the spread multiplier and plus the slippage of data/execution_costs.json when given.
"""
from __future__ import annotations
from pathlib import Path
import math

import numpy as np
import pandas as pd

from .. import indicators as ind
from . import setups as su
from . import strategy_test as st

MINUTE = 60_000_000_000
EXITS = [(k, ratio, minutes) for k in (1.0, 2.0) for ratio in (1.0, 2.0) for minutes in (120, 480)]


def infer_point(close: np.ndarray) -> float:
    """Smallest price step seen in the data (guards against a missing symbol spec)."""
    sample = np.unique(np.round(close[-200_000:].astype('float64'), 6))
    steps = np.diff(sample); steps = steps[steps > 0]
    if not len(steps): return 0.01
    step = float(np.quantile(steps, 0.01))
    return float(10 ** math.floor(math.log10(step) + 1e-9)) if step > 0 else 0.01


def load(history: Path, symbol: str, specs: dict, spread_mult: float = 1.0) -> dict:
    frames = st.read_frames(Path(history), symbol, 1.0)
    m1, m15 = frames['M1'], frames['M15']
    h1 = st._resample(m15, '1h'); d1 = st._resample(m15, '1D')
    spec_point = st.point_of(symbol, specs) if symbol in specs else None
    point = infer_point(m1['close'].to_numpy())
    if spec_point and 0.1 <= spec_point / point <= 10: point = spec_point
    times = m1.index.tz_convert(None).to_numpy().astype('datetime64[ns]').astype(np.int64)
    recent = m1['spread'][m1.index >= m1.index[-1] - pd.Timedelta(days=365)]
    by_hour = recent.groupby(recent.index.hour).median().reindex(range(24)).ffill().bfill().fillna(0).to_numpy()
    spread_price = by_hour[m1.index.hour] * point * float(spread_mult)
    return {'symbol': symbol, 'm1': m1, 'm15': m15, 'h1': h1, 'd1': d1, 'times': times, 'point': point,
            'spec_point': spec_point, 'spread': spread_price.astype('float64'),
            'spread_median': float(np.median(by_hour) * point * spread_mult)}


def events(data: dict) -> pd.DataFrame:
    """Every setup occurrence with its entry bar, M15 ATR and the chart context."""
    m15 = data['m15']
    flags = su.detect(m15, data['h1'], data['d1'])
    ctx = su.context(m15, data['h1'])
    atr15 = ind.atr(m15, 14).to_numpy()
    close_ns = (m15.index + pd.Timedelta('15min')).tz_convert(None).to_numpy().astype('datetime64[ns]').astype(np.int64)
    entry = np.searchsorted(data['times'], close_ns, side='left')
    ok_bar = entry < len(data['times'])
    gap = np.where(ok_bar, data['times'][np.clip(entry, 0, len(data['times']) - 1)] - close_ns, np.inf)
    rows = []
    for name in flags.columns:
        sig = flags[name].to_numpy()
        idx = np.flatnonzero((sig != 0) & ok_bar & (gap <= 5 * MINUTE) & np.isfinite(atr15) & (atr15 > 0))
        if not len(idx): continue
        rows.append(pd.DataFrame({'setup': name, 'direction': sig[idx].astype(np.int8), 'entry': entry[idx],
                                  'time_ns': close_ns[idx], 'atr15': atr15[idx]}).join(ctx.iloc[idx].reset_index(drop=True)))
    if not rows: return pd.DataFrame()
    out = pd.concat(rows, ignore_index=True)
    out = out.dropna().reset_index(drop=True)
    out['year'] = pd.to_datetime(out['time_ns']).dt.year
    return out


def outcomes(data: dict, ev: pd.DataFrame, slippage_price: float = 0.0, chunk: int = 5_000) -> np.ndarray:
    """R of every event for every exit in EXITS (shape events x exits); NaN when the window crosses a close."""
    m1 = data['m1']; o = m1['open'].to_numpy(); hi = m1['high'].to_numpy(); lo = m1['low'].to_numpy(); cl = m1['close'].to_numpy()
    times = data['times']; spread = data['spread']; n = len(o)
    result = np.full((len(ev), len(EXITS)), np.nan, dtype='float32')
    horizons = sorted({m for _, _, m in EXITS}); longest = horizons[-1]
    for start in range(0, len(ev), chunk):
        part = ev.iloc[start:start + chunk]
        e = part['entry'].to_numpy(); sign = part['direction'].to_numpy().astype('float64')
        valid = e + longest < n
        e = np.where(valid, e, 0)
        window = e[:, None] + np.arange(longest)[None, :]
        sp = spread[e]
        entry_px = o[e] + np.where(sign > 0, sp, 0.0) + sign * slippage_price
        # executable side: buys exit at bid (bars), sells exit at ask (bid + spread)
        best = np.where(sign[:, None] > 0, hi[window], lo[window] + sp[:, None])
        worst = np.where(sign[:, None] > 0, lo[window], hi[window] + sp[:, None])
        fav = (best - entry_px[:, None]) * sign[:, None]; adv = (entry_px[:, None] - worst) * sign[:, None]
        last_px = cl[window] + np.where(sign[:, None] > 0, 0.0, sp[:, None])
        for j, (k, ratio, minutes) in enumerate(EXITS):
            stop = k * part['atr15'].to_numpy(); target = stop * ratio
            f, a = fav[:, :minutes], adv[:, :minutes]
            s_hit = a >= stop[:, None]; t_hit = f >= target[:, None]
            big = minutes + 1
            fs = np.where(s_hit.any(1), s_hit.argmax(1), big); ft = np.where(t_hit.any(1), t_hit.argmax(1), big)
            stopped = (fs < big) & (fs <= ft); hit = ~stopped & (ft < big)
            final = (last_px[:, minutes - 1] - entry_px) * sign - slippage_price
            r = np.where(stopped, -1.0 - slippage_price / stop, np.where(hit, ratio - slippage_price / stop, final / stop))
            ok = valid & (times[np.clip(e + minutes - 1, 0, n - 1)] - times[e] <= (minutes + 60) * MINUTE)
            result[start:start + len(part), j] = np.where(ok, r, np.nan)
        del window, fav, adv, best, worst, last_px
    return result


def _knn_mean(train_x: np.ndarray, train_y: np.ndarray, test_x: np.ndarray, k: int, chunk: int = 2000) -> np.ndarray:
    if len(train_x) == 0: return np.full(len(test_x), np.nan)
    k = min(k, len(train_x)); out = np.empty(len(test_x)); tn = (train_x * train_x).sum(1)
    for s in range(0, len(test_x), chunk):
        q = test_x[s:s + chunk]
        d = (q * q).sum(1)[:, None] + tn[None, :] - 2.0 * (q @ train_x.T)      # squared distances, no 3-D array
        nearest = np.argpartition(d, k - 1, axis=1)[:, :k]
        out[s:s + chunk] = train_y[nearest].mean(1)
    return out


def _no_overlap(t_ns: np.ndarray, minutes: np.ndarray) -> np.ndarray:
    """Keep a trade only when the previous kept trade of the same group is finished."""
    keep = np.zeros(len(t_ns), dtype=bool); busy_until = -1
    for i in np.argsort(t_ns, kind='stable'):
        if t_ns[i] >= busy_until:
            keep[i] = True; busy_until = t_ns[i] + int(minutes[i]) * MINUTE
    return keep


def walk_forward(ev: pd.DataFrame, r: np.ndarray, *, first_test_year: int | None = None, train_years: int = 6,
                 min_train: int = 150, k: int = 100, min_edge: float = 0.05, max_train: int = 20_000) -> pd.DataFrame:
    """Taken and baseline trades per year using only earlier years (see module doc)."""
    feats = [c for c in ev.columns if c not in ('setup', 'direction', 'entry', 'time_ns', 'atr15', 'year')]
    years = sorted(ev['year'].unique())
    first = first_test_year or (years[0] + 3)
    rows = []
    for year in [y for y in years if y >= first]:
        train_mask = (ev['year'] < year) & (ev['year'] >= year - train_years)
        test_mask = ev['year'] == year
        for (setup, direction), test in ev[test_mask].groupby(['setup', 'direction']):
            tr_idx = np.flatnonzero(train_mask & (ev['setup'] == setup) & (ev['direction'] == direction))
            if len(tr_idx) < min_train: continue
            tr_r = r[tr_idx]
            means = np.nanmean(tr_r, axis=0); counts = np.isfinite(tr_r).sum(0)
            means = np.where(counts >= min_train, means, -np.inf)
            j = int(np.argmax(means))
            if not np.isfinite(means[j]): continue
            good = np.isfinite(tr_r[:, j]); tr_idx = tr_idx[good]; y_train = tr_r[good, j].astype('float64')
            if len(tr_idx) > max_train: tr_idx, y_train = tr_idx[-max_train:], y_train[-max_train:]
            x_train = ev.iloc[tr_idx][feats].to_numpy('float64')
            mu, sd = x_train.mean(0), x_train.std(0) + 1e-9
            te_idx = test.index.to_numpy(); actual = r[te_idx, j]
            okt = np.isfinite(actual); te_idx, actual = te_idx[okt], actual[okt]
            if not len(te_idx): continue
            pred = _knn_mean((x_train - mu) / sd, y_train, (ev.loc[te_idx, feats].to_numpy('float64') - mu) / sd, k)
            rows.append(pd.DataFrame({'year': year, 'setup': setup, 'direction': direction, 'exit': j,
                                      'time_ns': ev.loc[te_idx, 'time_ns'].to_numpy(), 'pred': pred, 'r': actual,
                                      'train_mean': float(means[j]), 'taken': pred > min_edge}))
    if not rows: return pd.DataFrame()
    out = pd.concat(rows, ignore_index=True)
    minutes = np.array([EXITS[j][2] for j in out['exit']])
    out['base_kept'] = False; out['taken_kept'] = False
    for _, g in out.groupby(['setup', 'direction']):
        out.loc[g.index, 'base_kept'] = _no_overlap(g['time_ns'].to_numpy(), minutes[g.index])
        t = g[g['taken']]
        if len(t): out.loc[t.index, 'taken_kept'] = _no_overlap(t['time_ns'].to_numpy(), minutes[t.index])
    return out


def stats(r) -> dict:
    r = np.asarray(r, dtype=float); r = r[np.isfinite(r)]
    if not len(r): return {'trades': 0, 'expectancy_r': None, 'win_rate': None, 'profit_factor': None, 'ci_low': None, 'ci_high': None, 'p_not_positive': None, 'total_r': 0.0}
    wins, losses = r[r > 0].sum(), -r[r < 0].sum()
    return {'trades': int(len(r)), 'expectancy_r': float(r.mean()), 'win_rate': float((r > 0).mean()),
            'profit_factor': float(wins / losses) if losses > 0 else None, 'total_r': float(r.sum()), **st.confidence(r)}
