import json

import numpy as np
import pandas as pd

from src.research import reconcile as rc


def _trade(symbol='GOLD', strategy='trend_pullback', r=0.5, slip=None, open_time='2026-11-16T10:00:05+00:00', direction='buy'):
    feats = {'sizing': {'stressed_risk_money': 10.0}}
    if slip is not None: feats['execution'] = {'slippage_points': slip}
    return {'symbol': symbol, 'strategy': strategy, 'direction': direction, 'status': 'closed', 'profit': r * 10, 'commission': 0, 'swap': 0,
            'open_time': open_time, 'features': json.dumps(feats)}


def test_execution_and_costs_never_cheaper_than_assumed():
    trades = [_trade(slip=s) for s in [3, 4, 5] * 10] + [_trade(symbol='US500Cash', slip=0.2)] * 25
    ex = rc.execution(trades, assumed_points=1.0)
    assert ex['GOLD']['median_points'] == 4 and ex['GOLD']['worse_than_assumed'] and not ex['US500Cash']['worse_than_assumed']
    costs = rc.costs_file(ex, {}, 1.0, 1.25)
    assert costs['GOLD']['slippage_points'] == 4.0 and costs['US500Cash']['slippage_points'] == 1.0   # better fills never lower the test cost
    assert costs['GOLD']['spread_mult'] == 1.25


def test_spread_ratio_and_suggested_multiplier():
    live = pd.DataFrame({'symbol': ['GOLD'] * 600, 'hour_utc': [h % 24 for h in range(600)], 'spread_price': [0.4] * 600})
    hist = {'GOLD': pd.Series([0.2] * 24, index=range(24))}
    out = rc.spread_ratio(live, hist, 1.25)['GOLD']
    assert out['median_ratio'] == 2.0 and out['suggested_mult'] == 2.0
    assert rc.costs_file({}, {'GOLD': out}, 1.0, 1.25)['GOLD']['spread_mult'] == 2.0


def test_results_verdicts():
    good = [_trade(r=v) for v in np.random.default_rng(1).normal(0.3, 0.5, 40)]
    bad = [_trade(strategy='mean_reversion', r=v) for v in np.random.default_rng(2).normal(-0.6, 0.5, 40)]
    few = [_trade(strategy='breakout', r=1.0)] * 5
    out = {r['strategy']: r for r in rc.results(good + bad + few, {('trend_pullback', 'GOLD'): 0.25, ('mean_reversion', 'GOLD'): 0.1})}
    assert out['trend_pullback']['verdict'] == 'uyğundur'
    assert out['mean_reversion']['verdict'] == 'canlı testdən PİSDİR'
    assert out['breakout']['verdict'] == 'az məlumat'


def test_time_machine_predictions_matched_to_trades():
    preds, trades = [], []
    for i in range(12):
        t = f'2026-11-16T{10 + i // 6:02d}:{(i % 6) * 10:02d}:00+00:00'
        preds.append({'time': t, 'source': 'bot', 'action': 'open', 'broker': 'GOLD', 'direction': 'buy', 'expectancy_r': i / 10})
        trades.append(_trade(r=i / 10, open_time=t.replace(':00+00', ':30+00')))
    preds.append({'time': '2026-11-16T12:00:00+00:00', 'source': 'bot', 'action': 'skip', 'broker': 'GOLD', 'direction': 'buy', 'expectancy_r': -1})
    out = rc.time_machine(preds, trades)
    assert out['enough'] and out['pairs'] == 12 and out['correlation'] > 0.99
    assert rc.time_machine(preds[:3], trades)['enough'] is False
