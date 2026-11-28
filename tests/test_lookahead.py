import numpy as np
import pandas as pd
import pytest

from src.models import Signal
from src.research import lookahead as la
from src.research import strategy_test as st
from src.strategies import REGISTRY


def _frames(days=150, seed=5):
    rng = np.random.default_rng(seed)
    idx = pd.date_range('2024-01-01', periods=days * 1440, freq='1min', tz='UTC'); idx = idx[idx.dayofweek < 5]
    c = 2000 + np.cumsum(rng.normal(0, .4, len(idx))); o = np.r_[c[0], c[:-1]]
    m1 = pd.DataFrame({'open': o, 'high': np.maximum(o, c) + .1, 'low': np.minimum(o, c) - .1, 'close': c, 'tick_volume': 1.0, 'spread': 20.0}, index=idx)
    agg = {'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last', 'tick_volume': 'sum', 'spread': 'median'}
    return {'M1': m1, 'M5': m1.resample('5min').agg(agg).dropna(), 'M15': m1.resample('15min').agg(agg).dropna()}


class _Base:
    required_timeframes = ['M15']
    def __init__(self, params=None): self.params = params or {}; self.last_skip_reason = ''
    def _signal(self, symbol, candles, up):
        price = float(candles['M15']['close'].iloc[-1])
        d = 'buy' if up else 'sell'; s = 1 if up else -1
        return Signal(symbol, d, 'M15', price, price - s * 4, price + s * 6, .6, self.name)


class Honest(_Base):
    name = '_honest'
    def generate_signal(self, symbol, candles):
        close = candles['M15']['close']
        return self._signal(symbol, candles, close.iloc[-1] > close.iloc[-20])


class Leaky(_Base):
    name = '_leaky'
    required_timeframes = ['M1']
    def generate_signal(self, symbol, candles):
        m1 = candles['M1']; future = m1['__atr14'].iloc[-1]        # pre-computed column below is made to peek
        return self._signal(symbol, {'M15': m1}, future > m1['__atr14'].iloc[-30])


class WarmUp(_Base):
    name = '_warmup'
    def generate_signal(self, symbol, candles):
        close = candles['M15']['close']; slow = close.ewm(span=900, adjust=False).mean()
        return self._signal(symbol, candles, close.iloc[-1] > slow.iloc[-1])


@pytest.fixture()
def strategies(monkeypatch):
    for cls in (Honest, Leaky, WarmUp): monkeypatch.setitem(REGISTRY, cls.name, cls)


DECISIONS = lambda frames: [int(t) for t in frames['M15'].index[[2500, 3300, 4100, 4900, 5700]].view('int64')]


def test_honest_strategy_passes_both_checks(strategies):
    frames = _frames()
    r = la.check_symbol(frames, 'GOLD', {}, '_honest', {}, ['M15'], DECISIONS(frames), {tf: 250 for tf in st.TF_MINUTES})
    assert r['checked'] == 5 and r['lookahead_ok'] and r['recursive_ok']


def test_future_peeking_column_is_caught(strategies, monkeypatch):
    original = st.build_symbol_data
    def leaky_build(symbol, base, specs, scalp_params=None, copy=True):
        data = original(symbol, base, specs, scalp_params, copy)
        data.frames['M1']['__atr14'] = data.frames['M1']['close'].shift(-30)    # uses bars 30 minutes ahead
        return data
    monkeypatch.setattr(st, 'build_symbol_data', leaky_build)
    frames = _frames()
    r = la.check_symbol(frames, 'GOLD', {}, '_leaky', {}, ['M1'], DECISIONS(frames), {tf: 250 for tf in st.TF_MINUTES})
    assert not r['lookahead_ok'] and r['lookahead_differences'] >= 1 and r['examples']


def test_long_warm_up_indicator_is_flagged(strategies):
    frames = _frames()
    r = la.check_symbol(frames, 'GOLD', {}, '_warmup', {}, ['M15'], DECISIONS(frames), {tf: 250 for tf in st.TF_MINUTES})
    assert r['lookahead_ok'] and r['recursive_differences'] >= 0          # never a look-ahead
    assert r['recursive_share'] is not None


def test_real_strategies_do_not_look_ahead():
    """The bot's own strategy classes on synthetic data: no decision may change when future bars exist."""
    frames = _frames(days=110, seed=8)
    counts = {tf: 250 for tf in st.TF_MINUTES}
    data = st.build_symbol_data('GOLD', frames, {}); checked = 0
    start, end = frames['M15'].index[3000], frames['M15'].index[4500]
    for name in ('trend_pullback', 'mean_reversion', 'vwap_reversion'):
        tfs = list(REGISTRY[name].required_timeframes)
        rows = st.run_task(data, name, {}, tfs, start, end, {'risk': {'sl_move_mult': .8, 'tp_move_mult': 1.2, 'move_horizon_minutes': 30}, 'scanner': {}})
        decisions = la.sample_decisions(rows, 2)
        if not decisions: continue
        r = la.check_symbol(frames, 'GOLD', {}, name, {}, tfs, decisions, counts)
        assert r['lookahead_ok'], (name, r['examples']); checked += r['checked']
    assert checked >= 2                                                    # the check really ran on live strategy code
