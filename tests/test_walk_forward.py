import numpy as np
import pandas as pd

from src.research import walk_forward as wf


def _trades(seed=2):
    rng = np.random.default_rng(seed); rows = []
    for year in range(2016, 2025):
        base = pd.Timestamp(f'{year}-01-03', tz='UTC').value
        for i in range(300):
            t = base + i * 3 * 86_400_000_000_000 // 4
            for strategy, edge in (('good', 0.25), ('noise', 0.0)):
                r = rng.normal(edge, 1.0)
                rows.append({'strategy': strategy, 'symbol': 'GOLD', 'session': 'London 07-12', 'entry_ns': t, 'decision_ns': t,
                             'mtf_ok': bool(i % 2), 'a_net_r': r, 'a_exit_ns': t + 1, 'b_net_r': r, 'b_exit_ns': t + 1})
    return pd.DataFrame(rows)


def test_strategy_walk_forward_keeps_the_persistent_edge():
    out = wf.strategy_walk_forward(wf.long_table(_trades()), lookback_years=3, min_trades=60)
    assert out['years'] and out['years'][0]['year'] == 2019                 # first year with 3 years before it
    assert out['total']['expectancy_r'] > 0.1 and out['total']['ci_low'] > 0
    picks = ' '.join(p for year in out['picks_by_year'].values() for p in year)
    assert 'good' in picks
    good_years = sum(1 for k, v in out['pick_counts'].items() if k.startswith('good'))
    assert good_years >= 1 and max(v for k, v in out['pick_counts'].items() if k.startswith('good')) >= 4
    assert out['baseline_total']['expectancy_r'] < out['total']['expectancy_r']


def test_selection_rejects_small_or_lucky_samples():
    table = wf.long_table(_trades())
    few = table[table['year'] == 2016].head(30)
    assert wf.select(few, min_trades=60) == {}


def test_exit_walk_forward_compares_with_the_current_setting():
    rng = np.random.default_rng(4); rows = []
    grid = [(0.4, 1.0, 15), (0.8, 1.5, 30)]
    for year in range(2017, 2024):
        base = pd.Timestamp(f'{year}-01-03', tz='UTC').value
        for i in range(200):
            t = base + i * 86_400_000_000_000
            rows.append({'strategy': 's', 'symbol': 'GOLD', 'entry_ns': t, 'g0_net_r': rng.normal(0.2, 1), 'g0_exit_ns': t + 1,
                         'g1_net_r': rng.normal(-0.1, 1), 'g1_exit_ns': t + 1})
    res = wf.exit_walk_forward(pd.DataFrame(rows), grid, (0.8, 1.5, 30), lookback_years=3, min_trades=60)
    assert len(res) == 1 and res[0]['walk_forward']['expectancy_r'] > res[0]['current']['expectancy_r']
    assert res[0]['last_choice'] == [0.4, 1.0, 15] and res[0]['distinct_choices'] == 1
