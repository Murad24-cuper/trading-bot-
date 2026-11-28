import numpy as np
import pandas as pd

from src.research import setup_machine as sm
from src.research import setups as su
from src.research import strategy_test as st


def _m1(days=40, seed=3, drift=0.0):
    idx = pd.date_range('2020-01-06', periods=days * 1440, freq='1min', tz='UTC')
    idx = idx[idx.dayofweek < 5]
    rng = np.random.default_rng(seed)
    close = 2000 + np.cumsum(rng.normal(drift, 0.3, len(idx)))
    noise = np.abs(rng.normal(0, 0.15, len(idx)))
    df = pd.DataFrame({'open': np.r_[close[0], close[:-1]], 'close': close}, index=idx)
    df['high'] = df[['open', 'close']].max(1) + noise; df['low'] = df[['open', 'close']].min(1) - noise
    df['spread'] = 20.0; df['tick_volume'] = 1
    return df


def _data(m1):
    m15 = st._resample(m1, '15min'); h1 = st._resample(m15, '1h'); d1 = st._resample(m15, '1D')
    times = m1.index.tz_convert(None).to_numpy().astype('datetime64[ns]').astype(np.int64)
    return {'symbol': 'X', 'm1': m1, 'm15': m15, 'h1': h1, 'd1': d1, 'times': times, 'point': 0.01,
            'spec_point': 0.01, 'spread': np.full(len(m1), 0.2), 'spread_median': 0.2}


def test_detectors_and_context_do_not_look_ahead():
    m1 = _m1(30); d = _data(m1)
    full = su.detect(d['m15'], d['h1'], d['d1']); ctx = su.context(d['m15'], d['h1'])
    cut = d['m15'].index[len(d['m15']) * 2 // 3]
    m15c = d['m15'][d['m15'].index <= cut]
    h1c = st._resample(m15c, '1h'); d1c = st._resample(m15c, '1D')
    part = su.detect(m15c, h1c, d1c); ctxp = su.context(m15c, h1c)
    pd.testing.assert_frame_equal(full.loc[part.index], part)
    common = ctxp.dropna().index
    np.testing.assert_allclose(ctx.loc[common].to_numpy(), ctxp.loc[common].to_numpy(), rtol=1e-5, atol=1e-5)
    assert set(full.columns) == set(su.SETUPS)
    assert (full != 0).sum().sum() > 0


def test_outcome_of_a_clean_rise_is_the_target():
    m1 = _m1(5)
    n = len(m1); m1['open'] = 2000 + np.arange(n) * 0.5; m1['close'] = m1['open'] + 0.5
    m1['high'] = m1['close'] + 0.01; m1['low'] = m1['open'] - 0.01
    d = _data(m1); d['spread'] = np.zeros(n)
    ev = pd.DataFrame({'setup': ['x', 'x'], 'direction': np.array([1, -1], dtype=np.int8), 'entry': [100, 100],
                       'time_ns': d['times'][[100, 100]], 'atr15': [5.0, 5.0]})
    r = sm.outcomes(d, ev)
    for j, (k, ratio, minutes) in enumerate(sm.EXITS):
        assert r[0, j] == ratio                      # buy: target first
        assert r[1, j] == -1.0                       # sell: stop first


def test_walk_forward_on_random_walk_finds_no_edge():
    m1 = _m1(5 * 260, seed=5)   # ~5 years of weekdays
    d = _data(m1)
    ev = sm.events(d); assert len(ev) > 1000
    r = sm.outcomes(d, ev)
    wf = sm.walk_forward(ev, r, k=50, min_edge=0.05, train_years=3)
    assert not wf.empty and wf['year'].min() >= ev['year'].min() + 3
    taken = sm.stats(wf.loc[wf['taken_kept'], 'r'])
    base = sm.stats(wf.loc[wf['base_kept'], 'r'])
    assert base['trades'] > 0
    # costs make a random walk lose; picking similar charts must not invent a large edge
    assert taken['trades'] == 0 or taken['expectancy_r'] < 0.15


def test_infer_point():
    assert sm.infer_point(np.round(np.cumsum(np.full(1000, 0.01)) + 2000, 2)) == 0.01
    assert sm.infer_point(np.round(np.arange(1000) * 0.001 + 25, 3)) == 0.001
