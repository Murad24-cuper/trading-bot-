"""The well-known chart setups traders learn, written as exact rules so the time machine can use them.

Every detector looks only at CLOSED bars: a value on the bar that opens at t is known when that bar
closes (t + bar length); entries are made at the next M1 open after that close. +1 = buy setup,
-1 = sell setup, 0 = nothing. Popular does not mean proven: each setup is judged by the long-history
test (scripts/setup_machine.py), never trusted by name.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .. import indicators as ind

# name -> (family, short Azerbaijani description) — shown in the report
SETUPS = {
    'ema_cross_20_50':   ('trend', 'EMA20 EMA50-ni kəsir'),
    'golden_cross':      ('trend', 'H1 SMA50 SMA200-ü kəsir (qızıl/ölüm kəsişməsi)'),
    'macd_cross':        ('trend', 'MACD siqnal xəttini kəsir'),
    'supertrend_flip':   ('trend', 'Supertrend (10, 3) istiqaməti dəyişir'),
    'adx_trend_pullback':('trend', 'ADX>25 trenddə EMA20-yə geri çəkilmə'),
    'donchian_20':       ('trend', '20 şamın ən yüksəyini/aşağısını qırır (Turtle)'),
    'ichimoku_cloud':    ('trend', 'Qiymət buludun üstündə/altında, Tenkan Kijun-u kəsir'),
    'rsi2_connors':      ('reversion', 'RSI(2) <10 / >90, SMA200 istiqamətində'),
    'rsi_30_70':         ('reversion', 'RSI(14) 30/70 zonasından geri qayıdır'),
    'bollinger_reentry': ('reversion', 'Bollinger zolağından kənarda bağlanıb içəri qayıdır'),
    'stoch_extreme':     ('reversion', 'Stochastic 20/80 zonasında kəsişir'),
    'squeeze_release':   ('breakout', 'Bollinger Keltner-in içindən çıxır (TTM squeeze)'),
    'inside_bar_break':  ('breakout', 'Daxili şamın ana şamını qırması'),
    'nr7_break':         ('breakout', '7 şamın ən dar şamından sonra qırılma'),
    'engulfing':         ('price_action', 'Udan şam (engulfing)'),
    'pin_bar':           ('price_action', '20 şamın ucunda pin bar (çəkic / atıcı ulduz)'),
    'structure_break':   ('price_action', 'Son swing nöqtəsinin qırılması (BOS)'),
    'liquidity_sweep':   ('price_action', '20 şamın ucunu iynə ilə keçib geri bağlanır (turtle soup)'),
    'fair_value_gap':    ('price_action', '3 şamlıq boşluq (FVG) yaranır'),
    'fib_pullback':      ('price_action', 'Trenddə son dalğanın 50–61.8%-nə geri çəkilmə'),
    'pivot_bounce':      ('price_action', 'Gündəlik pivot S1/R1 səviyyəsindən geri dönüş'),
}


def _cross(a: pd.Series, b: pd.Series) -> np.ndarray:
    up = (a > b) & (a.shift(1) <= b.shift(1)); down = (a < b) & (a.shift(1) >= b.shift(1))
    return np.where(up, 1, np.where(down, -1, 0))


def _sign(buy, sell) -> np.ndarray:
    buy = np.asarray(buy, dtype=bool); sell = np.asarray(sell, dtype=bool)
    return np.where(buy & ~sell, 1, np.where(sell & ~buy, -1, 0))


def supertrend(df: pd.DataFrame, period: int = 10, mult: float = 3.0) -> np.ndarray:
    hl2 = ((df['high'] + df['low']) / 2).to_numpy(); atr = ind.atr(df, period).to_numpy(); close = df['close'].to_numpy()
    upper = hl2 + mult * atr; lower = hl2 - mult * atr
    n = len(df); direction = np.zeros(n, dtype=np.int8); fu = np.full(n, np.nan); fl = np.full(n, np.nan)
    for i in range(n):
        if not np.isfinite(atr[i]): continue
        if i == 0 or not np.isfinite(fu[i - 1]):
            fu[i], fl[i], direction[i] = upper[i], lower[i], 1; continue
        fu[i] = upper[i] if (upper[i] < fu[i - 1] or close[i - 1] > fu[i - 1]) else fu[i - 1]
        fl[i] = lower[i] if (lower[i] > fl[i - 1] or close[i - 1] < fl[i - 1]) else fl[i - 1]
        prev = direction[i - 1] or 1
        direction[i] = 1 if close[i] > fu[i - 1] else (-1 if close[i] < fl[i - 1] else prev)
    return direction


def detect(m15: pd.DataFrame, h1: pd.DataFrame, d1: pd.DataFrame) -> pd.DataFrame:
    """One column per setup on the M15 bars (index = M15 open time). H1/D1 inputs use only bars
    closed before the M15 bar closes."""
    o, h, l, c = (m15[k] for k in ('open', 'high', 'low', 'close'))
    atr = ind.atr(m15, 14)
    out = {}
    e20, e50 = ind.ema(c, 20), ind.ema(c, 50)
    out['ema_cross_20_50'] = _cross(e20, e50)
    # H1 golden cross, mapped to M15 bars after the H1 bar closed
    gc = pd.Series(_cross(ind.sma(h1['close'], 50), ind.sma(h1['close'], 200)), index=h1.index)
    out['golden_cross'] = _on_close(gc, h1.index, '1h', m15.index, only_event=True)
    mc = ind.macd(c); out['macd_cross'] = _cross(mc['macd'], mc['macd_signal'])
    st = supertrend(m15); flip = np.r_[0, np.diff(st.astype(np.int16))]
    out['supertrend_flip'] = np.where(flip > 0, 1, np.where(flip < 0, -1, 0))
    a = ind.adx(m15)
    trend_up = (a['adx'] > 25) & (a['plus_di'] > a['minus_di']) & (e20 > e50)
    trend_dn = (a['adx'] > 25) & (a['minus_di'] > a['plus_di']) & (e20 < e50)
    out['adx_trend_pullback'] = _sign(trend_up & (l <= e20) & (c > e20), trend_dn & (h >= e20) & (c < e20))
    hi20, lo20 = h.rolling(20).max().shift(1), l.rolling(20).min().shift(1)
    out['donchian_20'] = _sign((c > hi20) & (c.shift(1) <= hi20.shift(1)), (c < lo20) & (c.shift(1) >= lo20.shift(1)))
    tenkan = (h.rolling(9).max() + l.rolling(9).min()) / 2; kijun = (h.rolling(26).max() + l.rolling(26).min()) / 2
    span_a = ((tenkan + kijun) / 2).shift(26); span_b = ((h.rolling(52).max() + l.rolling(52).min()) / 2).shift(26)
    top, bottom = np.maximum(span_a, span_b), np.minimum(span_a, span_b)
    tk = _cross(tenkan, kijun)
    out['ichimoku_cloud'] = np.where((tk == 1) & (c > top), 1, np.where((tk == -1) & (c < bottom), -1, 0))
    r2 = ind.rsi(c, 2); s200 = ind.sma(c, 200)
    out['rsi2_connors'] = _sign((r2 < 10) & (c > s200) & (r2.shift(1) >= 10), (r2 > 90) & (c < s200) & (r2.shift(1) <= 90))
    r14 = ind.rsi(c, 14)
    out['rsi_30_70'] = _sign((r14 > 30) & (r14.shift(1) <= 30), (r14 < 70) & (r14.shift(1) >= 70))
    bb = ind.bollinger(c)
    out['bollinger_reentry'] = _sign((c.shift(1) < bb['bb_lower'].shift(1)) & (c > bb['bb_lower']),
                                     (c.shift(1) > bb['bb_upper'].shift(1)) & (c < bb['bb_upper']))
    low14, high14 = l.rolling(14).min(), h.rolling(14).max()
    k = 100 * (c - low14) / (high14 - low14).replace(0, np.nan); d = k.rolling(3).mean()
    kd = _cross(k, d)
    out['stoch_extreme'] = np.where((kd == 1) & (d < 20), 1, np.where((kd == -1) & (d > 80), -1, 0))
    kel_up = ind.ema(c, 20) + 1.5 * atr; kel_dn = ind.ema(c, 20) - 1.5 * atr
    squeezed = (bb['bb_upper'] < kel_up) & (bb['bb_lower'] > kel_dn)
    released = squeezed.shift(1, fill_value=False) & ~squeezed
    mom = c - c.shift(12)
    out['squeeze_release'] = _sign(released & (mom > 0), released & (mom < 0))
    inside = (h.shift(1) < h.shift(2)) & (l.shift(1) > l.shift(2))           # bar t-1 inside bar t-2
    out['inside_bar_break'] = _sign(inside & (c > h.shift(2)), inside & (c < l.shift(2)))
    rng = h - l; nr7 = rng.shift(1) <= rng.shift(1).rolling(7).min()
    out['nr7_break'] = _sign(nr7 & (c > h.shift(1)), nr7 & (c < l.shift(1)))
    body, pbody = c - o, c.shift(1) - o.shift(1)
    out['engulfing'] = _sign((pbody < 0) & (body > 0) & (c >= o.shift(1)) & (o <= c.shift(1)),
                             (pbody > 0) & (body < 0) & (c <= o.shift(1)) & (o >= c.shift(1)))
    full = (h - l).replace(0, np.nan); upper_w = h - np.maximum(o, c); lower_w = np.minimum(o, c) - l
    at_low = l <= l.rolling(20).min(); at_high = h >= h.rolling(20).max()
    out['pin_bar'] = _sign(at_low & (lower_w >= 0.6 * full) & (body.abs() <= 0.3 * full),
                           at_high & (upper_w >= 0.6 * full) & (body.abs() <= 0.3 * full))
    # swing points confirmed 2 bars later (fractal 2/2): known only after the right side closed
    sh = (h.shift(2) > h.shift(3)) & (h.shift(2) > h.shift(4)) & (h.shift(2) > h.shift(1)) & (h.shift(2) > h)
    sl = (l.shift(2) < l.shift(3)) & (l.shift(2) < l.shift(4)) & (l.shift(2) < l.shift(1)) & (l.shift(2) < l)
    last_sh = h.shift(2).where(sh).ffill(); last_sl = l.shift(2).where(sl).ffill()
    out['structure_break'] = _sign((c > last_sh) & (c.shift(1) <= last_sh.shift(1)), (c < last_sl) & (c.shift(1) >= last_sl.shift(1)))
    out['liquidity_sweep'] = _sign((l < lo20) & (c > lo20), (h > hi20) & (c < hi20))
    out['fair_value_gap'] = _sign((l > h.shift(2)) & ((l - h.shift(2)) > 0.3 * atr), (h < l.shift(2)) & ((l.shift(2) - h) > 0.3 * atr))
    swing_hi, swing_lo = h.rolling(50).max(), l.rolling(50).min(); leg = (swing_hi - swing_lo)
    up_tr = (e50 > e50.shift(10)); dn_tr = (e50 < e50.shift(10))
    zone_buy = (c <= swing_hi - 0.5 * leg) & (c >= swing_hi - 0.618 * leg) & (c > o)
    zone_sell = (c >= swing_lo + 0.5 * leg) & (c <= swing_lo + 0.618 * leg) & (c < o)
    fib = pd.Series(_sign(up_tr & zone_buy, dn_tr & zone_sell), index=m15.index)
    out['fib_pullback'] = np.where(fib != fib.shift(1), fib, 0)              # first bar in the zone only
    # daily classic pivots from the previous closed day
    piv = (d1['high'] + d1['low'] + d1['close']) / 3
    s1 = (2 * piv - d1['high']); r1 = (2 * piv - d1['low'])
    s1m = _on_close(s1, d1.index, '1D', m15.index); r1m = _on_close(r1, d1.index, '1D', m15.index)
    out['pivot_bounce'] = _sign((l <= s1m) & (c > s1m) & (c > o), (h >= r1m) & (c < r1m) & (c < o))
    frame = pd.DataFrame({k: np.nan_to_num(np.asarray(v, dtype='float64')).astype(np.int8) for k, v in out.items()}, index=m15.index)
    return frame


def _on_close(values: pd.Series, index, rule: str, target: pd.DatetimeIndex, only_event: bool = False):
    """Value of a higher-timeframe series on each M15 bar, available only after the HTF bar closed
    (by the CLOSE of the M15 bar). only_event: the value appears on the first M15 bar after the close."""
    length = pd.Timedelta(rule)
    known_at = pd.DatetimeIndex(index) + length               # HTF close
    src = pd.Series(np.asarray(values, dtype='float64'), index=known_at)
    m15_close = target + pd.Timedelta('15min')
    pos = src.index.searchsorted(m15_close, side='right') - 1
    vals = np.where(pos >= 0, src.to_numpy()[np.clip(pos, 0, None)], np.nan)
    if only_event:
        first = np.r_[True, pos[1:] != pos[:-1]]
        vals = np.where(first, vals, 0)
    return vals


def context(m15: pd.DataFrame, h1: pd.DataFrame) -> pd.DataFrame:
    """What the chart looks like at each M15 close, for the 'similar moment' search (no future)."""
    c, h, l = m15['close'], m15['high'], m15['low']
    atr = ind.atr(m15, 14).replace(0, np.nan)
    a = ind.adx(m15)
    e20, e50 = ind.ema(c, 20), ind.ema(c, 50)
    day = m15.index.floor('1D')
    day_hi = h.groupby(day).cummax(); day_lo = l.groupby(day).cummin()
    hc = pd.Series(_on_close(h1['close'], h1.index, '1h', m15.index), index=m15.index)
    h1_trend = (hc - pd.Series(hc).shift(16)) / atr                     # 4h move in ATR
    shape = {f'ret_{i}': (c.shift(i) - c.shift(i + 1)) / atr for i in range(6)}   # last 6 M15 bars
    hours = m15.index.hour + m15.index.minute / 60
    frame = pd.DataFrame({
        'hour_sin': np.sin(2 * np.pi * hours / 24), 'hour_cos': np.cos(2 * np.pi * hours / 24),
        'adx': a['adx'] / 50, 'trend': (e20 - e50) / atr, 'h1_move': h1_trend,
        'vol': np.log(atr / atr.rolling(500, min_periods=50).median()),
        'to_day_high': (day_hi - c) / atr, 'to_day_low': (c - day_lo) / atr, **shape}, index=m15.index)
    return frame.clip(-6, 6).astype('float32')
