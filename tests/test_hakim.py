"""Hakim (shadow decision layer): cautious cell choice, cost and news filters, shrunk witnesses, setups on history."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from src import hakim as hk
from src.news import CalendarEvent, archive_events

NOW = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)


def cell(stop_name='Normal', scale=1.0, ratio=1.5, minutes=60, exp=0.05, n=400, target=.4, stop=.5, time=.1, stop_distance=5.0):
    return {'stop_name': stop_name, 'scale': scale, 'ratio': ratio, 'minutes': minutes, 'expectancy_r': exp, 'n': n,
            'target': target, 'stop': stop, 'time': time, 'win': target, 'stop_distance': stop_distance, 'target_distance': stop_distance * ratio}


def judge_with(tmp_path, cells, events=(), spread=0.3, slip=0.0, live=None, cfg=None):
    settings = SimpleNamespace(root=tmp_path, data_dir=tmp_path / 'data', config={'hakim': cfg or {}})
    (tmp_path / 'data').mkdir(exist_ok=True)
    h = hk.Hakim(settings)
    return h.judge(symbol='GOLD', logical='GOLD', broker='GOLD', direction='buy', strategy='donchian_breakout', cells=cells,
                   spread=spread, slippage=slip, events=list(events), now=NOW, live=live)


def test_cautious_value_prefers_evidence_over_a_lucky_average():
    lucky = cell(exp=0.12, n=20)            # few similar moments
    solid = cell(exp=0.06, n=2000)
    assert hk.cautious(solid, 1.0, 4.0) > hk.cautious(lucky, 1.0, 4.0)


def test_costly_short_stops_are_dropped(tmp_path):
    cells = [cell('Çox qısa', 0.5, exp=0.2, n=3000, stop_distance=1.0), cell('Normal', 1.0, exp=0.05, n=3000, stop_distance=5.0)]
    v = judge_with(tmp_path, cells, spread=0.3)
    assert v['dropped']['cost'] == 1 and v['cell']['stop_name'] == 'Normal'


def test_no_setting_runs_into_an_upcoming_release(tmp_path):
    cpi = CalendarEvent(NOW + timedelta(minutes=45), 'USD', 'HIGH', 'CPI m/m')
    cells = [cell(minutes=30, exp=0.05, n=3000), cell(minutes=60, exp=0.2, n=3000), cell(minutes=120, exp=0.3, n=3000)]
    v = judge_with(tmp_path, cells, events=[cpi])
    assert v['cell']['minutes'] == 30 and v['dropped']['news_ahead'] == 2


def test_after_a_hot_release_short_stops_are_dropped(tmp_path):
    (tmp_path / 'data' / 'research').mkdir(parents=True)
    (tmp_path / 'data' / 'research' / 'news_witness.json').write_text(json.dumps(
        {'symbols': {'GOLD': {'window': {'before': 0, 'after': 30}, 'profile': [[0, 2.5], [5, 2.2], [10, 1.8], [15, 1.2]]}}, 'directional': []}))
    nfp = CalendarEvent(NOW - timedelta(minutes=7), 'USD', 'HIGH', 'Non-Farm Employment Change')
    cells = [cell('Qısa', 0.75, exp=0.15, n=3000, stop_distance=4.0), cell('Geniş', 1.5, exp=0.06, n=3000, stop_distance=7.5, target=.55)]
    v = judge_with(tmp_path, cells, events=[nfp])
    assert v['dropped']['news_hot'] == 1 and v['cell']['stop_name'] == 'Geniş'


def test_skip_when_cautious_value_is_below_the_edge(tmp_path):
    v = judge_with(tmp_path, [cell(exp=0.03, n=200)])
    assert v['action'] == 'skip' and v['edge_r'] < 0.02
    v = judge_with(tmp_path, [cell(exp=0.30, n=8000)])
    assert v['action'] == 'open'


def test_live_record_is_shrunk_and_bounded(tmp_path):
    base = judge_with(tmp_path, [cell(exp=0.2, n=8000)])['edge_r']
    few = judge_with(tmp_path, [cell(exp=0.2, n=8000)], live={'trades': 3, 'live_r': 2.0})['edge_r'] - base
    many = judge_with(tmp_path, [cell(exp=0.2, n=8000)], live={'trades': 300, 'live_r': 2.0})['edge_r'] - base
    assert 0 < few < many <= 0.1 + 1e-9


def test_setups_on_the_bots_history_file(tmp_path):
    from src import parquet_compat
    hist = tmp_path / 'data' / 'history'; hist.mkdir(parents=True)
    idx = pd.date_range('2026-10-01', periods=3000, freq='15min', tz='UTC', name='time')
    c = 2600 + np.cumsum(np.random.default_rng(2).normal(0, 1, len(idx)))
    frame = pd.DataFrame({'open': c, 'high': c + 1, 'low': c - 1, 'close': c, 'tick_volume': 1, 'spread': 30}, index=idx)
    parquet_compat.write_parquet(frame, hist / 'GOLD_M15.parquet')
    (tmp_path / 'reports' / 'setup_machine').mkdir(parents=True)
    from src.research import setups as su
    table = [{'symbol': 'GOLD', 'setup': s, 'base': {'trades': 1000, 'expectancy_r': -0.15}} for s in su.SETUPS]
    (tmp_path / 'reports' / 'setup_machine' / 'summary.json').write_text(json.dumps({'table': table}))
    settings = SimpleNamespace(root=tmp_path, data_dir=tmp_path / 'data', config={})
    out = hk.Hakim(settings).setups_now('GOLD', 'GOLD', 'buy')
    assert all(abs(s['relative_r']) < 1e-9 for s in out)            # every setup = the average → no opinion


def test_news_archive_keeps_weeks_and_fills_actuals(tmp_path):
    e = CalendarEvent(NOW, 'USD', 'High', 'CPI m/m', '', '0.3%', '0.2%')
    assert archive_events([e], tmp_path) == 1
    e2 = CalendarEvent(NOW, 'USD', 'High', 'CPI m/m', '0.4%', '0.3%', '0.2%')
    assert archive_events([e2], tmp_path) == 0
    text = (tmp_path / 'ff_live_2026.csv').read_text()
    assert '0.4%' in text and text.count('CPI m/m') == 1


def _bot(tmp_path, shadow=True):
    import sqlite3
    db_path = tmp_path / 'b.db'
    with sqlite3.connect(db_path) as c: c.execute('CREATE TABLE IF NOT EXISTS strategy_guard(strategy TEXT, symbol TEXT, trades INT, live_r REAL)')
    class DB:
        def connect(self): return sqlite3.connect(db_path)
    return SimpleNamespace(settings=SimpleNamespace(root=tmp_path, data_dir=tmp_path, config={'hakim': {'shadow': shadow}}), db=DB(),
                           scanner=SimpleNamespace(_news_events=[]), _event=lambda *a: None, _last_account_type='DEMO')


def test_bot_shadow_writes_a_line_and_never_changes_the_decision(tmp_path):
    from src.bot import TradingBot
    bot = _bot(tmp_path)
    candidate = SimpleNamespace(strategy='donchian_breakout', symbol='GOLD', signal_row_id=7)
    signal = SimpleNamespace(direction='buy', entry_hint=2650.0)
    info = {'action': 'skip', 'symbol': 'GOLD', '_cells': [cell(exp=0.3, n=8000)], '_spread': 0.3, '_slip': 0.01}
    out = TradingBot._hakim_decide(bot, candidate, signal, dict(info), NOW)
    row = json.loads((tmp_path / 'hakim.jsonl').read_text().splitlines()[-1])
    assert row['hakim']['action'] == 'open' and row['tm']['action'] == 'skip' and row['agree'] is False and row['shadow']
    assert out == info


def test_bot_with_authority_takes_hakims_levels_or_skip(tmp_path):
    from src.bot import TradingBot
    bot = _bot(tmp_path, shadow=False)
    candidate = SimpleNamespace(strategy='donchian_breakout', symbol='GOLD', signal_row_id=7)
    signal = SimpleNamespace(direction='sell', entry_hint=2650.0)
    good = {'action': 'skip', 'symbol': 'GOLD', '_cells': [cell(exp=0.3, n=8000, stop_distance=5.0, ratio=1.5, minutes=60)], '_spread': 0.3, '_slip': 0.01}
    out = TradingBot._hakim_decide(bot, candidate, signal, good, NOW)
    assert out['action'] == 'levels' and out['sl'] == 2655.0 and out['tp'] == 2642.5 and out['hold_minutes'] == 60 and out['plain_exit']
    bad = {'action': 'levels', 'symbol': 'GOLD', '_cells': [cell(exp=0.01, n=100)], '_spread': 0.3, '_slip': 0.01}
    assert TradingBot._hakim_decide(bot, candidate, signal, bad, NOW)['action'] == 'skip'
    bot._last_account_type = 'REAL'                       # never decides on a real account
    assert TradingBot._hakim_decide(bot, candidate, signal, bad, NOW)['action'] == 'levels'


def test_replay_counts_stop_target_and_time():
    from src.panel.sim import replay_r
    t0 = datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc)
    idx = pd.date_range(t0, periods=200, freq='min', tz='UTC').tz_convert(None).to_numpy().astype('datetime64[ns]').astype(np.int64)
    c = np.full(200, 100.0); h = c + 0.1; l = c - 0.1
    h[20] = 102.5                                                            # target 2 reached at minute 20
    s = (idx, h, l, c)
    assert replay_r(s, t0, 'buy', 100.0, 1.0, 2.0, 60) == pytest.approx(2.0)
    assert replay_r(s, t0, 'sell', 100.0, 1.0, 2.0, 60) == pytest.approx(-1.0)   # same bar = stop for the sell
    assert replay_r(s, t0, 'buy', 100.0, 1.0, 2.0, 10, spread=0.1) == pytest.approx(-0.1)
    assert replay_r(s, t0 + timedelta(minutes=180), 'buy', 100.0, 1.0, 2.0, 60) is None    # bars not there yet
