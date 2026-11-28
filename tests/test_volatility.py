import numpy as np
import pandas as pd

from src.research import volatility as vol


def _clustered(days=120, seed=3):
    """Volatility clusters + busy hours (13-16 UTC), like gold/indices."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range('2023-01-02', periods=days * 1440, freq='1min', tz='UTC'); idx = idx[idx.dayofweek < 5]
    n = len(idx); logv = np.zeros(n); e = rng.normal(size=n)
    for i in range(1, n): logv[i] = 0.995 * logv[i - 1] + 0.07 * e[i]
    season = np.where((idx.hour >= 13) & (idx.hour < 16), 1.0, 0.0)
    sigma = 0.0004 * np.exp(logv + season)
    c = 2000 * np.exp(np.cumsum(rng.normal(0, 1, n) * sigma)); o = np.r_[c[0], c[:-1]]
    w = np.abs(rng.normal(0, 1, n)) * sigma * c
    return pd.DataFrame({'open': o, 'high': np.maximum(o, c) + w, 'low': np.minimum(o, c) - w, 'close': c}, index=idx)


def test_har_beats_atr_on_clustered_volatility_out_of_sample():
    m1 = _clustered(); data = vol.build(m1)
    cut = data['times'][int(len(data['times']) * 0.6)]
    model = vol.fit(data, data['times'] < cut)
    out = vol.evaluate(model, data, data['times'] >= cut)
    assert out['rows'] > 1000 and out['har_better'] and out['improvement'] > 0.01
    assert len(model['beta']) == 6 and model['seasonal']


def test_features_use_only_the_past_and_skip_market_closes():
    m1 = _clustered(days=20); a = vol.build(m1)
    changed = m1.copy(); k = 9000; changed.iloc[k:, changed.columns.get_loc('close')] *= 1.05
    b = vol.build(changed)
    for w in vol.WINDOWS: assert np.allclose(a['past'][w][:k], b['past'][w][:k], equal_nan=True)
    assert np.allclose(a['atr_rel2'][:k], b['atr_rel2'][:k], equal_nan=True)
    monday = np.flatnonzero(np.diff(a['times']) > 5 * vol.MINUTE)[0]
    assert np.isnan(a['future'][monday - 10])                       # a 30-minute window across the weekend is not a target


def test_sigma_is_positive_and_in_price_units():
    m1 = _clustered(days=30); data = vol.build(m1)
    model = vol.fit(data, np.ones(len(data['times']), dtype=bool))
    s = vol.sigma_price(model, data)
    finite = s[np.isfinite(s)]
    assert len(finite) and (finite > 0).all() and 0.05 < np.median(finite) < 50
