"""Kairos panel: the new page at /, the old one at /classic, the Axın paths endpoint and the 80-setting grid."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

pytest.importorskip('fastapi')
pytest.importorskip('httpx')

from src.panel import sim
from tests.test_panel_app import panel, _login  # noqa: F401  (fixture reuse)


def _market(data: Path, now: datetime, start: float = 2650.0, step: float = 0.5):
    bars = [{'t': (now - timedelta(minutes=59 - i)).isoformat(), 'o': start + i * step, 'h': start + i * step + .2, 'l': start + i * step - .2, 'c': start + i * step}
            for i in range(60)]
    (data / 'market.json').write_text(json.dumps({'updated_at': now.isoformat(), 'symbols': [
        {'symbol': 'GOLD', 'broker': 'GOLD', 'bid': bars[-1]['c'], 'ask': bars[-1]['c'] + .3, 'spread': .3, 'digits': 2, 'candles': {'M1': bars, 'M5': bars, 'M15': bars},
         'auto': {'buy': {'entry': bars[-1]['c'] + .3, 'sl': bars[-1]['c'] - 4, 'tp': bars[-1]['c'] + 6, 'stop_distance': 4.3}}}]}))
    return bars


def test_flow_paths_in_r_and_dedup(tmp_path):
    now = datetime(2026, 11, 23, 12, 0, tzinfo=timezone.utc)
    bars = _market(tmp_path, now)
    at = bars[30]['t']; entry = bars[30]['c']
    signals = [
        {'id': 1, 'time': at, 'symbol': 'GOLD', 'strategy': 'ts_momentum', 'direction': 'buy', 'entry': entry, 'sl': entry - 5, 'tp': entry + 10, 'taken': 0, 'skip_reason': 'time machine: ən yaxşı ayar belə -0.04R'},
        {'id': 2, 'time': bars[32]['t'], 'symbol': 'GOLD', 'strategy': 'ts_momentum', 'direction': 'buy', 'entry': entry, 'sl': entry - 5, 'tp': entry + 10, 'taken': 0, 'skip_reason': 'same again'},
        {'id': 3, 'time': at, 'symbol': 'GOLD', 'strategy': 'donchian_breakout', 'direction': 'sell', 'entry': entry, 'sl': entry + 5, 'tp': entry - 10, 'taken': 1, 'skip_reason': ''},
    ]
    out = sim.flow(lambda sql, params=(): list(reversed(signals)), tmp_path, now=now, minutes=120)   # the DB returns newest first
    ids = [c['id'] for c in out['candidates']]
    assert ids == [1, 3]                                       # the repeat within 15 minutes counts once
    buy = out['candidates'][0]; sell = out['candidates'][1]
    assert buy['path'][0] == 0 and buy['path'][-1] == pytest.approx(29 * 0.5 / 5, abs=1e-3)   # price rose 14.5 = +2.9R for the buy
    assert sell['now_r'] == pytest.approx(-2.9, abs=1e-3) and sell['taken'] and sell['stage'] == 7
    assert buy['stage'] == 4 and buy['target_r'] == pytest.approx(2.0)
    assert out['summary']['up'] == 1 and out['summary']['down'] == 1 and out['summary']['opened'] == 1


def test_flow_without_market_file_has_no_paths(tmp_path):
    now = datetime(2026, 11, 23, 12, 0, tzinfo=timezone.utc)
    signals = [{'id': 1, 'time': now.isoformat(), 'symbol': 'GOLD', 'strategy': 's', 'direction': 'buy', 'entry': 1.0, 'sl': 0.9, 'tp': 1.2, 'taken': 0, 'skip_reason': 'x'}]
    out = sim.flow(lambda sql, params=(): signals, tmp_path, now=now)
    assert out['candidates'][0]['path'] == [] and out['summary']['with_path'] == 0


def test_new_page_and_classic(panel):  # noqa: F811
    client, _, _ = panel
    page = client.get('/').text
    assert '/static/o/obs.js?v=' in page and '/static/o/obs3d.js?v=' in page and '/static/o/obs.css?v=' in page
    old = client.get('/kohne').text                           # the previous panel stays until the new one is approved
    assert '/static/k/kairos.js?v=' in old and '/static/k/kairos.css?v=' in old
    assert client.get('/classic').status_code == 404
    for f in ('obs.js', 'obs3d.js', 'obs.css', 'fonts/ibm-plex-sans-latin-400-normal.woff2'):
        assert client.get('/static/o/' + f).status_code == 200
    assert client.get('/static/k/kairos.js').status_code == 200
    css = client.get('/static/o/obs.css').text
    assert 'fonts.googleapis' not in page and 'PlexMono' in css           # fonts are served by the panel itself


def test_flow_and_plan_endpoints(panel, monkeypatch):  # noqa: F811
    client, root, _ = panel
    _login(client)
    _market(root / 'data', datetime.now(timezone.utc))
    data = client.get('/api/flow?minutes=60').json()
    assert data['minutes'] == 60 and 'summary' in data and len(data['stages']) == 8
    assert data['candidates'] and data['candidates'][0]['path']          # the fixture's signal now has a path
    cells = [{'minutes': m, 'stop_name': n, 'scale': 1.0, 'ratio': r, 'expectancy_r': 0.01 * r, 'target': .3, 'stop': .4, 'win': .5, 'n': 300, 'stop_distance': 1, 'target_distance': r}
             for m in (30, 60) for n in ('Qısa', 'Normal') for r in (1.0, 2.0)]
    monkeypatch.setattr(sim, '_index', lambda settings, data_dir, symbol: {})
    monkeypatch.setattr(sim.tm, 'live_state', lambda m1, m15: {'atr': 1.0, 'trend': 1})
    monkeypatch.setattr(sim.tm, 'plan', lambda index, **kw: {'enough': True, 'analogs': 300, 'match': 'x', 'cells': cells, 'best': cells[-1]})
    res = client.post('/api/plan', json={'symbol': 'GOLD', 'direction': 'buy'}, headers={'X-Panel': '1'})
    assert res.status_code == 200, res.text
    body = res.json()
    assert len(body['cells']) == 8 and body['best']['ratio'] == 2.0 and body['stops'][0] == 'Çox qısa'
    assert client.post('/api/plan', json={'symbol': 'GOLD', 'direction': 'up'}, headers={'X-Panel': '1'}).status_code == 400
    strategies = client.get('/api/strategies').json()['strategies']
    assert all('symbols' in s for s in strategies)


def test_flow_live_shows_cycles_and_closed_market(tmp_path):
    now = datetime(2026, 11, 23, 12, 0, tzinfo=timezone.utc)
    _market(tmp_path, now - timedelta(hours=40))            # weekend: last bar 40 hours old
    cycles = [{'time': (now - timedelta(minutes=5 * i)).isoformat(), 'symbols_scanned': 4, 'filters_passed': 0, 'signals': 0, 'passed_risk': 0, 'orders': 0,
               'filter_rejections': json.dumps({'tick unavailable': 3}), 'signal_rejections': '{}', 'risk_rejections': '{}', 'order_rejections': '{}'} for i in range(3)]
    status = [{'time': now.isoformat(), 'cycle': 7, 'scan_seconds': 1.2, 'scan_groups_open': '{}', 'strategy_diagnostics': json.dumps({'donchian_breakout': {'no_donchian_breakout': 2}}), 'scan_rejections': '{}'}]
    def rows_fn(sql, params=()):
        return cycles if 'scan_funnel' in sql else status if 'bot_status' in sql else []
    live = sim.flow_live(rows_fn, tmp_path, now=now)
    assert [c['time'] for c in live['cycles']] == sorted(c['time'] for c in cycles)          # oldest first
    assert live['cycles'][0]['reasons'][0]['reason'].startswith('qiymət gəlmir')
    assert live['interval_seconds'] == 300 and live['last_cycle_age'] == 0
    assert live['strategies'][0]['reasons'][0]['reason'] == 'Donchian qırılması yoxdur'
    gold = live['symbols'][0]
    assert gold['open'] is False and gold['bar_age_minutes'] > 60 * 39 and len(gold['closes']) == 60


def test_flow_paths_from_history_files_and_week_fallback(tmp_path):
    import pandas as pd
    from src import parquet_compat
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    start = now - timedelta(days=2)
    index = pd.date_range(start, periods=180, freq='min', tz='UTC', name='time')
    frame = pd.DataFrame({'open': 100.0, 'high': 101.0, 'low': 99.0, 'close': [100.0 + i * 0.1 for i in range(180)]}, index=index)
    hist = tmp_path / 'history'; hist.mkdir()
    parquet_compat.write_parquet(frame, hist / 'GOLD_M1.parquet')
    signals = [{'id': 9, 'time': (start + timedelta(minutes=10)).isoformat(), 'symbol': 'GOLD', 'strategy': 's', 'direction': 'buy', 'entry': 101.0, 'sl': 100.0, 'tp': 103.0, 'taken': 1, 'skip_reason': ''}]
    def rows_fn(sql, params=()):
        return [] if 'LIMIT 5000' in sql else signals            # nothing in the last two hours, one candidate two days ago
    out = sim.flow(rows_fn, tmp_path, now=now, minutes=120, history_dirs=[hist])
    assert out['extended_from'] == signals[0]['time']
    path = out['candidates'][0]['path']
    assert path[0] == pytest.approx(0.0) and path[10] == pytest.approx(1.0) and len(path) == 120


def test_live_threads_follow_each_cycle():
    now = datetime(2026, 11, 23, 12, 0, tzinfo=timezone.utc)
    t1, t2 = now - timedelta(minutes=2), now - timedelta(minutes=1)
    cycles = [{'time': t1.isoformat(), 'symbols_scanned': 4, 'filters_passed': 2, 'signals': 2, 'passed_risk': 0, 'orders': 0, 'filter_rejections': '{}', 'signal_rejections': '{}', 'risk_rejections': '{}', 'order_rejections': '{}'},
              {'time': t2.isoformat(), 'symbols_scanned': 4, 'filters_passed': 1, 'signals': 1, 'passed_risk': 1, 'orders': 1, 'filter_rejections': '{}', 'signal_rejections': '{}', 'risk_rejections': '{}', 'order_rejections': '{}'}]
    sigs = [{'time': (t1 - timedelta(seconds=5)).isoformat(), 'taken': 0, 'skip_reason': 'time machine: ən yaxşı ayar belə -0.04R'},
            {'time': (t2 - timedelta(seconds=5)).isoformat(), 'taken': 1, 'skip_reason': ''}]
    def rows_fn(sql, params=()):
        if 'scan_funnel' in sql: return list(reversed(cycles))
        if 'FROM signals' in sql: return sigs
        return []
    live = sim.flow_live(rows_fn, Path('/nonexistent'), now=now)
    first = sorted(st for c, st in live['threads'] if c == 0); second = sorted(st for c, st in live['threads'] if c == 1)
    assert first == [1, 1, 2, 4]          # 2 failed the filter, 1 found no signal, 1 stopped at the time machine
    assert second == [1, 1, 1, 7]         # 3 failed the filter, 1 opened


def test_live_endpoint(panel):  # noqa: F811
    client, root, _ = panel
    _login(client)
    _market(root / 'data', datetime.now(timezone.utc))
    body = client.get('/api/live').json()
    assert {'live', 'pipeline', 'candidates'} <= set(body) and 'threads' in body['live'] and body['live']['symbols'][0]['open']


def test_office_page_endpoint_and_switch(panel):  # noqa: F811
    client, root, _ = panel
    _login(client); h = {'X-Panel': '1'}
    from src.panel import app as panel_app
    assert client.get('/api/office').json()['ready'] in (True, False)
    from src.office.core import Office
    o = Office(panel_app.data_dir(), {}); o.heartbeat('muhafizeci', 'Mühafizəçi', 'r', 'working', 'salam')
    d = client.get('/api/office').json()
    assert d['ready'] and d['agents'][0]['say'] == 'salam' and d['act'] == {'muhafizeci': True, 'texnik': True} and 'kpi' in d
    assert client.post('/api/office/act', json={'agent': 'muhafizeci', 'on': False}).status_code == 400      # no X-Panel header
    assert client.post('/api/office/act', json={'agent': 'hakim', 'on': True}, headers=h).status_code == 400
    assert client.post('/api/office/act', json={'agent': 'muhafizeci', 'on': False}, headers=h).json()['on'] is False
    assert client.get('/api/office').json()['act']['muhafizeci'] is False and not o.can_act('muhafizeci')
    js = client.get('/static/k/kairos.js').text
    assert "key: 'ofis'" in js and 'async function pageOffice' in js
    js = client.get('/static/o/obs.js').text
    assert "key: 'ofis'" in js and 'async function pageOffice' in js and 'isoRoom(' in js
