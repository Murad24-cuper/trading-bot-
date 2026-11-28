import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np

from src.office.agents import Accountant, Guard, Technician
from src.office.core import Office
from src.office.runtime import OfficeRuntime
from src.office.sim import GuardParams, guard_action, lock_stop, replay

NOW = datetime(2026, 11, 30, 10, tzinfo=timezone.utc)


def office(tmp_path, act=None):
    return Office(tmp_path, {'office': {'act': act or {}}})


# ---------------- core
def test_params_are_clamped_and_every_change_is_kept(tmp_path):
    o = office(tmp_path)
    assert o.param('muhafizeci', 'lock_keep', 0.5, 0.4, 0.8) == 0.5
    assert o.set_param('muhafizeci', 'lock_keep', 0.95, 0.4, 0.8, 'test') == 0.8          # bound fixed in code
    o.set_param('muhafizeci', 'lock_keep', 0.6, 0.4, 0.8, 'again')
    snap = o.snapshot()
    assert [h['new'] for h in snap['param_history']] == [0.6, 0.8]
    assert o.param('muhafizeci', 'lock_keep', 0.5, 0.4, 0.8) == 0.6


def test_acting_needs_both_switches(tmp_path):
    assert Office(tmp_path, {}).can_act('muhafizeci')                                    # first wave on by default
    assert not Office(tmp_path, {}).can_act('analitik')
    assert not Office(tmp_path, {'office': {'enabled': False}}).can_act('muhafizeci')
    assert not Office(tmp_path, {'office': {'act': {'muhafizeci': False}}}).can_act('muhafizeci')


def test_journal_and_mistake_book(tmp_path):
    o = office(tmp_path)
    i = o.decide('hakim', 'entry', 'GOLD', 'open', 'test', {'x': 1}, acted=True, ticket=7)
    assert o.has_decision('hakim', 'entry', 7) and [d['id'] for d in o.unresolved(7)] == [i]
    o.resolve(i, -1.0, 'wrong', 'təsdiqlədi, nəticə -1R')
    assert o.unresolved(7) == [] and o.snapshot()['stats']['hakim']['n'] == 1


# ---------------- guard rules
def test_lock_keeps_part_of_the_best_move_and_covers_costs():
    p = GuardParams(lock_start_r=0.5, lock_keep=0.5)
    assert lock_stop('buy', 100, 2, 0.4, 0.1, p) is None
    assert lock_stop('buy', 100, 2, 1.0, 0.1, p) == 101.0                     # keeps 0.5R of a 1R move
    assert lock_stop('sell', 100, 2, 0.6, 0.8, p) == 99.2                     # never below the costs
    act = guard_action('buy', 100, 101.6, 2, 0.0, 10, 98, 0.1, p)            # +0.8R now
    assert act[0] == 'lock' and abs(act[1] - 100.8) < 1e-9
    assert guard_action('buy', 100, 101.6, 2, 0.8, 11, 100.8, 0.1, p) is None  # already there: no spam


def test_lock_never_puts_the_stop_beyond_the_market():
    p = GuardParams(lock_start_r=0.5, lock_keep=0.5)
    assert guard_action('buy', 100, 100.2, 2, 2.0, 30, 98, 0.0, p) is None   # 2R best, price back near entry


def test_early_exit_only_when_enabled_and_never_in_favour():
    p = GuardParams(early_enabled=True, early_minutes=20, early_exit_r=-0.5)
    assert guard_action('buy', 100, 98.9, 2, 0.0, 25, 98, 0.0, p)[0] == 'exit'
    assert guard_action('buy', 100, 98.9, 2, 0.0, 10, 98, 0.0, p) is None    # too early
    assert guard_action('buy', 100, 98.9, 2, 0.4, 25, 98, 0.0, p) is None    # it had gone in favour
    assert guard_action('buy', 100, 98.9, 2, 0.0, 25, 98, 0.0, GuardParams()) is None


def test_replay_turns_a_giveback_into_a_kept_profit():
    # up to +1R, then all the way down to the stop
    high = np.array([101.0, 102.0, 101.0, 99.0, 98.5]); low = np.array([100.0, 101.0, 99.5, 97.0, 97.0]); close = np.array([101, 101.8, 100.0, 98, 97.5], float)
    plain = replay('buy', 100, 98, 104, high, low, close, 5, 0.0, None)
    guarded = replay('buy', 100, 98, 104, high, low, close, 5, 0.0, GuardParams(lock_start_r=0.5, lock_keep=0.5))
    assert plain == -1.0 and guarded == 0.5
    assert replay('buy', 100, 98, 104, high[:2], low[:2], close[:2], 5, 0.0, None) is None   # bars missing


# ---------------- agents against a fake bot view
class FakeExec:
    def __init__(self): self.calls = []
    def modify_sl_tp(self, t, sl, tp): self.calls.append(('sl', t, round(sl, 6), tp)); return True
    def close_position(self, t, reason): self.calls.append(('close', t, reason)); return NS(success=True)


def ctx_with(tmp_path, positions, bid, notes):
    mt5 = NS(POSITION_TYPE_BUY=0)
    return NS(mt5=mt5, executor=FakeExec(), now=NOW, root=tmp_path,
              open_positions=lambda: positions, tick=lambda s: NS(bid=bid, ask=bid + 0.1),
              age_minutes=lambda p: 30.0, hold_minutes=lambda r: 120.0, notify=lambda k, t: notes.append(t))


def position(ticket=5, sl=98.0):
    pos = NS(ticket=ticket, symbol='GOLD', type=0, price_open=100.0, sl=sl, tp=104.0, volume=0.1)
    row = {'ticket': ticket, 'strategy': 'volatility_scalp', 'initial_risk': 2.0, 'peak_favorable_r': 0.9, 'features': '{}'}
    return pos, row


def test_guard_moves_the_stop_once_and_writes_why(tmp_path):
    notes = []; o = office(tmp_path); g = Guard(o)
    ctx = ctx_with(tmp_path, [position()], 101.8, notes)
    assert g.run(ctx) == 1 and g.run(ctx) == 0                               # second cycle: nothing new
    assert ctx.executor.calls == [('sl', 5, 100.9, 104.0)]                    # keeps 0.45R of the 0.9R best
    d = o.recent(5, 'muhafizeci')[0]
    assert d['acted'] == 1 and d['kind'] == 'lock' and json.loads(d['context'])['stop_before'] == 98.0 and notes


def test_guard_only_advises_when_its_switch_is_off(tmp_path):
    o = office(tmp_path, {'muhafizeci': False}); g = Guard(o)
    ctx = ctx_with(tmp_path, [position()], 101.8, [])
    g.run(ctx)
    assert ctx.executor.calls == [] and o.recent(5, 'muhafizeci')[0]['acted'] == 0


def test_guard_leaves_manual_trades_alone(tmp_path):
    pos, row = position(); row['strategy'] = 'manual:market'
    ctx = ctx_with(tmp_path, [(pos, row)], 101.8, [])
    Guard(office(tmp_path)).run(ctx)
    assert ctx.executor.calls == []


def tech_ctx(tmp_path, pause_minutes, manual=False, healthy=True):
    (tmp_path / 'STOP').write_text('PAUSE\n')
    auto = {'time': (NOW - timedelta(minutes=pause_minutes)).isoformat(), 'message': 'Ardıcıl 3 əməliyyat sorğusu rədd edildi; STOP=PAUSE'}
    return NS(now=NOW, root=tmp_path, status=lambda: {'mt5_connected': int(healthy), 'trade_allowed': int(healthy), 'cycle': 9},
              last_auto_pause=lambda: auto, manual_pause_after=lambda t: manual, notify=lambda k, t: None)


def test_technician_resumes_an_automatic_pause_when_healthy(tmp_path):
    o = office(tmp_path); t = Technician(o)
    t.run(tech_ctx(tmp_path, 5)); assert (tmp_path / 'STOP').exists()      # too soon
    t.run(tech_ctx(tmp_path, 20, healthy=False)); assert (tmp_path / 'STOP').exists()
    t.run(tech_ctx(tmp_path, 20, manual=True)); assert (tmp_path / 'STOP').exists()   # owner paused after it
    t.run(tech_ctx(tmp_path, 20)); assert not (tmp_path / 'STOP').exists()
    t.run(tech_ctx(tmp_path, 20)); t.run(tech_ctx(tmp_path, 20))
    assert (tmp_path / 'STOP').exists()                                        # at most two a day


def test_accountant_marks_a_lock_that_cost_money_as_a_mistake(tmp_path):
    o = office(tmp_path)
    started = NOW - timedelta(hours=3)
    ctx_info = {'direction': 'buy', 'entry': 100.0, 'risk': 2.0, 'stop_before': 98.0, 'tp': 104.0, 'hold_minutes': 60, 'age_minutes': 10, 'cost': 0.0}
    i = o.decide('muhafizeci', 'lock', 'GOLD', 'lock', 'x', ctx_info, acted=True, ticket=9)
    with o.connect() as c: c.execute('UPDATE decisions SET time=? WHERE id=?', (started.isoformat(), i))
    closed = {'ticket': 9, 'symbol': 'GOLD', 'direction': 'buy', 'open_price': 100.0, 'close_price': 101.0, 'initial_risk': 2.0}
    rising = (np.linspace(100.5, 105, 60), np.linspace(100, 104, 60), np.linspace(100.2, 104.8, 60))   # target was reached later
    ctx = NS(now=NOW, closed_trades_since=lambda since: [closed], m1_after=lambda s, t: rising)
    Accountant(o).run(ctx)
    d = o.recent(1, 'muhafizeci')[0]
    assert d['verdict'] == 'mistake' and 'kilid' in d['mistake'] and d['outcome_r'] == 0.5


# ---------------- runtime
def fake_bot(tmp_path):
    db = NS(get_bot_status=lambda: {}, get_open_trades=lambda: [], connect=None)
    return NS(settings=NS(root=tmp_path, config={}, magic_number=1), _data_dir=tmp_path, client=NS(mt5=NS()), executor=None, db=db,
              _owned_positions=lambda: [], scanner=None)


def test_signals_are_routed_and_not_repeated(tmp_path):
    rt = OfficeRuntime(fake_bot(tmp_path))
    rt.observe_signal('GOLD', 'ts_momentum', False, 'time machine: ən yaxşı ayar belə -0.03R', 'risk')
    rt.observe_signal('GOLD', 'ts_momentum', False, 'time machine: ən yaxşı ayar belə -0.05R', 'risk')   # same story
    rt.observe_signal('US500Cash', 'volatility_scalp', False, 'total open stop risk cap reached', 'risk')
    rt.observe_signal('GOLD', 'ts_momentum', False, 'Refused open: volume', 'order')
    rt.observe_signal('GOLD', 'ts_momentum', True, '', 'risk')
    agents = [d['agent'] for d in rt.office.recent(10)]
    assert sorted(agents) == ['hakim', 'risk', 'texnik']


def test_a_broken_agent_never_stops_the_tick(tmp_path):
    rt = OfficeRuntime(fake_bot(tmp_path))
    rt.tick(NOW)                                                              # fake bot lacks most things
    names = {a['name'] for a in rt.office.snapshot()['agents']}
    assert len(names) >= 5


def test_office_can_be_switched_off(tmp_path):
    bot = fake_bot(tmp_path); bot.settings.config = {'office': {'enabled': False}}
    rt = OfficeRuntime(bot); rt.tick(NOW); rt.observe_signal('GOLD', 's', False, 'x', 'risk')
    assert rt.office.snapshot()['agents'] == [] and rt.office.recent() == []


def test_training_variants_cover_lock_and_early_exit():
    import importlib.util
    spec = importlib.util.spec_from_file_location('office_train', Path(__file__).resolve().parents[1] / 'scripts' / 'office_train.py')
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    names = [n for n, _ in mod.variants()]
    assert names[0] == 'yoxdur' and len(names) == 1 + 4 * 3 * 4
    assert mod.stats([1.0, -1.0, None, 0.5]) == {'n': 3, 'mean_r': 0.1667, 'win': 0.667, 'avg_win': 0.75, 'avg_loss': -1.0, 'total_r': 0.5}
