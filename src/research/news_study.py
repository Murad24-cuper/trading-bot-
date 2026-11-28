"""News on the long history: how each economic release moved our symbols, and whether that is tradeable.

Inputs
  * the ForexFactory calendar archive 2007-01 → 2025-04 (CSV: DateTime, Currency, Impact, Event, Actual,
    Forecast, Previous, Detail), plus any weekly calendars the bot saved since (data/news_archive/*.csv);
  * the long one-minute history the research scripts already use (data/history_long).

Per event and symbol it measures the move from one minute before the release to +1/+5/+15/+30/+60/+240 minutes,
in units of that symbol's typical 15-minute move of the previous three days ("scale"), the largest move up and
down in the first hour, the drift of the hour before, and the volatility in 5-minute buckets around the release.

Surprise = actual − forecast, divided by the standard deviation of the PAST surprises of the same event (no look
ahead), signed with ForexFactory's "Usual Effect" so that + means good for the currency.

Times: the archive is in Asia/Tehran time. The offset written in the file is checked against releases whose time
is fixed in New York (08:30 ET: payrolls, CPI, claims, retail sales…): any whole-hour difference is corrected per
period, so a daylight-saving mistake in the archive cannot shift every release by an hour.
Research only: nothing here changes the live bot."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

HORIZONS = (1, 5, 15, 30, 60, 240)
BUCKETS = tuple(range(-60, 181, 5))            # volatility profile around the release, 5-minute buckets
NY_0830 = ('non-farm', 'nonfarm', 'cpi', 'unemployment claims', 'retail sales', 'ppi', 'core pce', 'gdp', 'durable goods',
           'trade balance', 'empire state', 'philly fed', 'housing starts', 'building permits')
MULT = {'K': 1e3, 'M': 1e6, 'B': 1e9, 'T': 1e12}


def parse_value(text) -> float:
    """'263K' → 263000, '-0.2%' → -0.2, '<0.10%' → 0.10, '' → nan."""
    if text is None or (isinstance(text, float) and math.isnan(text)): return float('nan')
    s = str(text).strip().replace(',', '').replace('<', '').replace('>', '')
    if not s: return float('nan')
    m = re.match(r'^([-+]?\d*\.?\d+)\s*([KMBT%]?)', s, re.I)
    if not m: return float('nan')
    v = float(m.group(1)); unit = m.group(2).upper()
    return v * MULT.get(unit, 1.0)


def usual_effect(detail) -> int:
    """+1 when 'Actual' greater than 'Forecast' is good for the currency, −1 when the reverse, 0 unknown."""
    d = str(detail or '').lower()
    if "'actual' greater than 'forecast' is good" in d or 'actual greater than forecast is good' in d: return 1
    if "'actual' less than 'forecast' is good" in d or 'actual less than forecast is good' in d: return -1
    return 0


def load_archive(paths) -> pd.DataFrame:
    frames = []
    for path in paths:
        path = Path(path)
        if not path.is_file(): continue
        f = pd.read_csv(path, dtype=str, keep_default_na=False)
        cols = {c.lower(): c for c in f.columns}
        pick = lambda *names: next((cols[n] for n in names if n in cols), None)
        t = pick('datetime', 'time', 'date'); cur = pick('currency'); imp = pick('impact', 'importance'); ev = pick('event', 'name', 'title')
        if not (t and cur and ev): continue
        clock = f[t].str.extract(r'[T ](\d{2}:\d{2}:\d{2})', expand=False).fillna('')
        out = pd.DataFrame({'time': pd.to_datetime(f[t], utc=True, errors='coerce'), 'currency': f[cur].str.upper().str.strip(),
                            'local_date': f[t].str.slice(0, 10), 'no_time': clock.isin(['00:00:00', '']),
                            'impact': f[imp].str.lower() if imp else 'high', 'event': f[ev].str.strip(),
                            'actual': f[pick('actual')].map(parse_value) if pick('actual') else np.nan,
                            'forecast': f[pick('forecast')].map(parse_value) if pick('forecast') else np.nan,
                            'previous': f[pick('previous')].map(parse_value) if pick('previous') else np.nan,
                            'effect': f[pick('detail')].map(usual_effect) if pick('detail') else 0})
        frames.append(out)
    if not frames: return pd.DataFrame(columns=['time', 'currency', 'impact', 'event', 'actual', 'forecast', 'previous', 'effect', 'local_date', 'no_time'])
    cal = pd.concat(frames, ignore_index=True).dropna(subset=['time'])
    cal['impact'] = cal['impact'].map(lambda s: 'high' if 'high' in s else 'medium' if 'med' in s else 'low' if 'low' in s else 'holiday' if 'holi' in s or 'non' in s else s)
    cal = cal[cal['impact'].isin(['high', 'medium'])]
    return cal.drop_duplicates(subset=['time', 'currency', 'event']).sort_values('time').reset_index(drop=True)


ZONES = {'USD': 'America/New_York', 'EUR': 'Europe/Berlin', 'GBP': 'Europe/London', 'JPY': 'Asia/Tokyo', 'AUD': 'Australia/Sydney',
         'CAD': 'America/Toronto', 'CHF': 'Europe/Zurich', 'NZD': 'Pacific/Auckland', 'CNY': 'Asia/Shanghai'}


def impute_times(cal: pd.DataFrame, min_known: int = 5, min_share: float = 0.5) -> tuple[pd.DataFrame, dict]:
    """From about 2012 the archive keeps only the DATE of many releases (local clock 00:00:00). A release keeps its
    clock in its home city (payrolls 08:30 New York, also when the US clock changes), so the missing time is taken
    from the same release's rows that still have one: the most common clock in the home zone.
    Releases without enough timed rows are dropped rather than guessed."""
    if 'no_time' not in cal: return cal, {'dated_only': 0}
    out = cal.copy(); fixed = dropped = 0; keep = np.ones(len(out), bool)
    for (cur, ev), idx in out.groupby(['currency', 'event']).groups.items():
        g = out.loc[idx]; miss = g['no_time'].to_numpy()
        zone = ZONES.get(cur, 'UTC')
        known = g.loc[~miss, 'time'].dt.tz_convert(zone).dt.strftime('%H:%M')
        if len(known) >= min_known and known.value_counts(normalize=True).iloc[0] >= 0.6:
            # a timed row one hour off the release's usual home clock = a daylight-saving week of the archive → snap
            hhmm = known.value_counts().index[0]; mins = int(hhmm[:2]) * 60 + int(hhmm[3:])
            k_local = g.loc[~miss, 'time'].dt.tz_convert(zone)
            off = (k_local.dt.hour * 60 + k_local.dt.minute - mins)
            snap = off.abs() == 60
            if snap.any():
                out.loc[snap[snap].index, 'time'] = out.loc[snap[snap].index, 'time'] - pd.to_timedelta(off[snap], unit='min')
                fixed += int(snap.sum())
        if not miss.any(): continue
        if len(known) >= min_known and known.value_counts(normalize=True).iloc[0] >= min_share:
            hhmm = known.value_counts().index[0]
            local = pd.to_datetime(g.loc[miss, 'local_date'] + ' ' + hhmm, errors='coerce')
            when = local.dt.tz_localize(zone, ambiguous='NaT', nonexistent='shift_forward').dt.tz_convert('UTC')
            out.loc[when.index, 'time'] = when
            fixed += int(when.notna().sum())
            bad = when.index[when.isna()]
        else:
            bad = g.index[miss]
        keep[out.index.get_indexer(bad)] = False; dropped += len(bad)
    out = out[keep & out['time'].notna().to_numpy()]
    return out.sort_values('time').reset_index(drop=True), {'dated_only': int(cal['no_time'].sum()), 'timed_from_history': fixed, 'dropped': dropped}


def calibrate_times(cal: pd.DataFrame, window_days: int = 45) -> tuple[pd.DataFrame, dict]:
    """Fix shifts of the archive's clock using USD releases fixed at 08:30 New York time.

    The difference to 08:30 New York is measured in minutes and accepted when it is a multiple of 15 minutes
    (Tehran is +03:30, so a wrong zone in the scraper shows up as 30 or 90 minutes, a daylight-saving slip as 60).
    The most common difference over ±`window_days` is applied to every release of that period."""
    name = cal['event'].str.lower()
    usd = cal[(cal['currency'] == 'USD') & name.str.contains('|'.join(NY_0830), regex=True) & ~name.str.contains('adp|bond|auction|speaks')]
    if usd.empty: return cal, {'checked': 0}
    expected = (usd['time'].dt.tz_convert('America/New_York').dt.normalize() + pd.to_timedelta(510, unit='min')).dt.tz_convert('UTC')
    diff = (expected - usd['time']).dt.total_seconds() / 60
    q = (diff / 15).round() * 15
    ok = (diff.abs() <= 240) & ((diff - q).abs() < 1)
    raw = q[ok].value_counts().head(6)
    naive_day = lambda ser: ser.dt.tz_convert(None).dt.floor('D')
    days = pd.DatetimeIndex(naive_day(usd['time'])[ok].to_numpy())
    shifts = q[ok].to_numpy()
    if not len(shifts): return cal, {'checked': int(len(usd)), 'matched': 0}
    order = np.argsort(days.asi8); days, shifts = days[order], shifts[order]
    smooth = {}
    lo = 0; hi = 0; n = len(days); w = np.int64(window_days * 86400 * 1e9)
    for i in range(n):
        while days.asi8[lo] < days.asi8[i] - w: lo += 1
        while hi < n and days.asi8[hi] <= days.asi8[i] + w: hi += 1
        vals, counts = np.unique(shifts[lo:hi], return_counts=True)
        smooth[days[i]] = float(vals[np.argmax(counts)])
    by_day = pd.Series(smooth).sort_index()
    all_days = naive_day(cal['time'])
    axis = pd.DatetimeIndex(sorted(set(all_days.to_numpy()) | set(by_day.index.to_numpy())))
    full = by_day.reindex(axis).ffill().bfill()
    fix = pd.Series(full.reindex(pd.DatetimeIndex(all_days.to_numpy())).to_numpy(), index=cal.index).fillna(0.0)
    out = cal.copy(); out['time'] = out['time'] + pd.to_timedelta(fix, unit='min')
    after = (expected - (usd['time'] + pd.to_timedelta(fix.loc[usd.index], unit='min'))).dt.total_seconds() / 60
    return out.sort_values('time').reset_index(drop=True), {
        'checked': int(len(usd)), 'matched': int(ok.sum()), 'shifted_rows': int((fix != 0).sum()),
        'raw_offsets_min': {str(int(k)): int(v) for k, v in raw.items()},
        'on_time_after_fix': round(float((after.abs() < 1).mean()), 3)}


def add_surprise(cal: pd.DataFrame, min_history: int = 8) -> pd.DataFrame:
    out = cal.copy()
    out['surprise'] = out['actual'] - out['forecast']
    z = np.full(len(out), np.nan)
    for _, idx in out.groupby(['currency', 'event']).groups.items():
        idx = np.asarray(sorted(idx, key=lambda i: out.at[i, 'time']))
        s = out.loc[idx, 'surprise'].to_numpy(float)
        past = pd.Series(s).shift(1)                 # only releases before this one
        sd = past.expanding(min_periods=min_history).std().to_numpy()
        with np.errstate(invalid='ignore', divide='ignore'):
            z[idx] = np.where(sd > 0, s / sd, np.nan)
    out['z'] = z
    out['z_good'] = out['z'] * out['effect'].replace(0, np.nan)   # + = good for the currency
    return out


@dataclass
class Prices:
    symbol: str
    t: np.ndarray        # minute open times, int64 ns
    c: np.ndarray
    h: np.ndarray
    l: np.ndarray
    spread: np.ndarray   # price units, current-broker median by hour
    scale: np.ndarray    # std of 15-minute changes of the previous 3 days, per bar


def prices_from(data: dict) -> Prices:
    m1 = data['m1']
    c15 = m1['close'].resample('15min').last().dropna()
    sd = c15.diff().rolling(288, min_periods=96).std().shift(1)         # 3 days of 15-minute bars, before the bar
    scale = sd.reindex(m1.index, method='ffill').to_numpy(float)
    return Prices(data['symbol'], data['times'], m1['close'].to_numpy(float), m1['high'].to_numpy(float), m1['low'].to_numpy(float),
                  np.asarray(data['spread'], float), scale)


def reactions(cal: pd.DataFrame, px: Prices, currencies: set[str], controls: int = 10) -> pd.DataFrame:
    """One row per release that touches this symbol (its currency) with the price reaction around it.

    Every release is also compared with the SAME minutes of the previous `controls` days (no release of that
    currency within 30 minutes): `vol_abn` and `abn15` are the release's volatility and 15-minute move divided by
    what those ordinary days did at the same time — so the US cash open or a quiet Asian night does not count as
    news effect."""
    ev = cal[cal['currency'].isin(currencies)]
    if ev.empty: return pd.DataFrame()
    MIN = 60_000_000_000; DAY = 1440 * MIN
    t0 = ev['time'].dt.tz_convert(None).to_numpy().astype('datetime64[ns]').astype(np.int64)
    all_t = np.sort(t0)
    i0 = np.searchsorted(px.t, t0 - MIN, side='left')                      # bar that opens one minute before
    n = len(px.t)
    cad = np.concatenate([[0.0], np.cumsum(np.abs(np.diff(px.c)))])         # cad[j] = path length from bar 0 to bar j
    offs = np.asarray(BUCKETS)
    def profile(a):
        s = a + offs; e = s + 5
        ok = (s >= 1) & (e < n)
        out = np.full(len(offs), np.nan)
        out[ok] = (cad[e[ok]] - cad[s[ok]]) / px.scale[a]
        return out
    def quiet(t):      # no release of these currencies within 30 minutes of t
        j = np.searchsorted(all_t, t - 30 * MIN)
        return j >= len(all_t) or all_t[j] > t + 30 * MIN
    rows = []
    for k, (row, a) in enumerate(zip(ev.itertuples(index=False), i0)):
        if a <= 60 or a + 241 >= n: continue
        if px.t[a] != t0[k] - MIN: continue                                 # market closed or gap at the release
        if px.t[a + 240] - px.t[a] > 250 * MIN: continue                     # gap inside the next 4 hours
        sc = px.scale[a]
        if not np.isfinite(sc) or sc <= 0: continue
        p0 = px.c[a]
        rec = {'time': row.time, 'currency': row.currency, 'impact': row.impact, 'event': row.event, 'z': row.z, 'z_good': row.z_good,
               'surprise': row.surprise, 'symbol': px.symbol, 'scale': sc, 'price': p0, 'spread': px.spread[a]}
        for hh in HORIZONS: rec[f'r{hh}'] = (px.c[a + hh] - p0) / sc
        rec['mfe60'] = (px.h[a + 1:a + 61].max() - p0) / sc; rec['mae60'] = (px.l[a + 1:a + 61].min() - p0) / sc
        rec['pre60'] = (p0 - px.c[a - 60]) / sc
        prof = profile(a); rec['vol'] = prof.tolist()
        cprof, c15 = [], []
        for d in range(1, controls + 8):
            if len(cprof) >= controls: break
            tc = t0[k] - d * DAY - MIN
            if not quiet(tc + MIN): continue
            b = np.searchsorted(px.t, tc)
            if b <= 60 or b + 20 >= n or px.t[b] != tc or not np.isfinite(px.scale[b]) or px.scale[b] <= 0: continue
            cprof.append(profile(b) * px.scale[b] / sc)                    # same price units as the release
            c15.append(abs(px.c[b + 15] - px.c[b]) / sc)
        if len(cprof) >= 3:
            base = np.nanmedian(np.vstack(cprof), axis=0)
            with np.errstate(invalid='ignore', divide='ignore'):
                rec['vol_abn'] = np.where(base > 0, prof / base, np.nan).tolist()
            m15 = float(np.median(c15))
            rec['abn15'] = abs(rec['r15']) / m15 if m15 > 0 else np.nan
        else:
            rec['vol_abn'] = [np.nan] * len(offs); rec['abn15'] = np.nan
        rows.append(rec)
    return pd.DataFrame(rows)


def baseline_vol(px: Prices, sample: int = 20_000, seed: int = 3) -> float:
    """Typical 5-minute path length (in scale units) at random times — the 1.0 of the volatility profile."""
    rng = np.random.default_rng(seed); n = len(px.c)
    idx = rng.integers(10, n - 10, size=min(sample, n // 2))
    vals = [np.abs(np.diff(px.c[i - 1:i + 5])).sum() / px.scale[i] for i in idx if np.isfinite(px.scale[i]) and px.scale[i] > 0 and px.t[i + 5] - px.t[i] <= 6 * 60_000_000_000]
    return float(np.median(vals)) if vals else float('nan')


def directional(df: pd.DataFrame, horizon: int, train_until: int) -> pd.DataFrame:
    """Does the price follow the surprise? Beta learned on years ≤ train_until, judged on the years after."""
    rows = []
    d = df.dropna(subset=['z_good', f'r{horizon}'])
    for (sym, event), g in d.groupby(['symbol', 'event']):
        tr = g[g['time'].dt.year <= train_until]; te = g[g['time'].dt.year > train_until]
        if len(tr) < 20 or len(te) < 10: continue
        x, y = tr['z_good'].to_numpy(), tr[f'r{horizon}'].to_numpy()
        beta = float(np.sum(x * y) / max(np.sum(x * x), 1e-12))
        corr_tr = float(np.corrcoef(x, y)[0, 1]) if np.std(x) > 0 and np.std(y) > 0 else float('nan')
        xt, yt = te['z_good'].to_numpy(), te[f'r{horizon}'].to_numpy()
        corr_te = float(np.corrcoef(xt, yt)[0, 1]) if np.std(xt) > 0 and np.std(yt) > 0 else float('nan')
        big = te[np.abs(te['z_good']) >= 1]
        hit = float((np.sign(big['z_good'] * beta) == np.sign(big[f'r{horizon}'])).mean()) if len(big) else float('nan')
        rows.append({'symbol': sym, 'event': event, 'n_train': len(tr), 'n_test': len(te), 'beta': beta, 'corr_train': corr_tr,
                     'corr_test': corr_te, 'big_surprises_test': len(big), 'hit_test': hit,
                     'mean_abs_move': float(g[f'r{horizon}'].abs().mean())})
    return pd.DataFrame(rows)


def trade_test(df: pd.DataFrame, entry_after: int, horizon: int, train_until: int, min_z: float = 1.0,
               slippage_scale: float = 0.05) -> pd.DataFrame:
    """Enter `entry_after` minutes after the release in the direction the train-years beta says, exit at `horizon`.
    Result in scale units after the spread at that hour and a slippage of `slippage_scale` scale per side."""
    out = []
    a, b = f'r{entry_after}', f'r{horizon}'
    d = df.dropna(subset=['z_good', a, b])
    for (sym, event), g in d.groupby(['symbol', 'event']):
        tr = g[g['time'].dt.year <= train_until]; te = g[(g['time'].dt.year > train_until) & (g['z_good'].abs() >= min_z)]
        if len(tr) < 20 or len(te) < 8: continue
        beta = float(np.sum(tr['z_good'] * tr[b]) / max(np.sum(tr['z_good'] ** 2), 1e-12))
        if beta == 0: continue
        side = np.sign(te['z_good'] * beta)
        gross = side * (te[b] - te[a])
        cost = te['spread'] / te['scale'] + 2 * slippage_scale
        net = gross - cost
        se = float(net.std(ddof=1) / math.sqrt(len(net))) if len(net) > 1 else float('nan')
        out.append({'symbol': sym, 'event': event, 'trades': len(net), 'mean_net': float(net.mean()), 'se': se,
                    't': float(net.mean() / se) if se and se > 0 else float('nan'), 'win': float((net > 0).mean()),
                    'mean_cost': float(cost.mean()), 'beta_sign': int(np.sign(beta))})
    return pd.DataFrame(out)


def blackout_profile(df: pd.DataFrame, base: float | None = None) -> pd.DataFrame:
    """5-minute volatility around releases relative to the same minutes of ordinary days (=1.0)."""
    if df.empty or 'vol_abn' not in df: return pd.DataFrame()
    v = np.vstack(df['vol_abn'].to_numpy())
    return pd.DataFrame({'minute': list(BUCKETS), 'median': np.nanmedian(v, axis=0), 'p75': np.nanpercentile(v, 75, axis=0)})


def suggested_window(profile: pd.DataFrame, threshold: float = 1.5) -> tuple[int | None, int | None]:
    """First/last minutes around the release whose median volatility stays above `threshold` × normal."""
    if profile.empty: return None, None
    hot = profile[profile['median'] >= threshold]['minute'].to_numpy()
    if not len(hot): return 0, 0
    before = int(-hot.min()) if hot.min() < 0 else 0
    after = int(hot.max() + 5) if hot.max() >= 0 else 0
    return before, after
