"""Training day for the office (run when the market is closed, e.g. Sunday). Reads only history and bot.db,
writes data/office.db (learned settings, board tables) and reports/office/training.{md,json}.

  Guard (Mühafizəçi): every profit-lock / early-exit variant is replayed on
    a) the bot's own closed trades (real entries, stops, targets and time limits) and
    b) many past moments per symbol (momentum entries, 1 ATR stop, 1.5x target, 120 min) from one-minute history;
    the lock is always on (the owner asked for it); its start and keep are chosen by the combined result, and the
    early exit is switched on only if it helps on both sets.
  Historian (Tarixçi): per symbol and UTC hour, the usual 15-minute move in ATR and how often a 30-minute move
    continues over the next hour.
  Accountant (Mühasib): the past trades graded by symbol, strategy and hour, plus trades that risked over 1.35%.
  Researcher (Tədqiqatçı): a summary on the board.

Usage: python scripts/office_train.py [--samples 800] [--dry-run]"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import parquet_compat  # noqa: E402
from src.office.agents import Guard  # noqa: E402
from src.office.core import Office  # noqa: E402
from src.office.sim import GuardParams, replay  # noqa: E402

DATA = ROOT / 'data'
LOCK_STARTS = (0.3, 0.5, 0.7, 1.0)
KEEPS = (0.5, 0.6, 0.7)
EARLY = (None, (15, -0.6), (20, -0.5), (30, -0.4))
SYMBOLS = ('GOLD', 'US500Cash', 'US100Cash', 'US30Cash', 'SILVER')


def variants():
    yield 'yoxdur', None
    for s in LOCK_STARTS:
        for k in KEEPS:
            for e in EARLY:
                p = GuardParams(lock_start_r=s, lock_keep=k, early_enabled=e is not None,
                                early_minutes=e[0] if e else 20, early_exit_r=e[1] if e else -0.5)
                yield f'kilid {s}R/{int(k * 100)}%' + (f' · erkən {e[0]}dəq {e[1]}R' if e else ''), p


def m1(symbol):
    for folder in ('history', 'history_long'):
        path = DATA / folder / f'{symbol}_M1.parquet'
        if path.is_file():
            frame = parquet_compat.read_parquet(path)
            if len(frame) > 5000: return frame.sort_index()
    return None


def stats(rs):
    a = np.array([r for r in rs if r is not None], float)
    if not len(a): return {'n': 0}
    w = a[a > 0]; l = a[a <= 0]
    return {'n': int(len(a)), 'mean_r': round(float(a.mean()), 4), 'win': round(float((a > 0).mean()), 3),
            'avg_win': round(float(w.mean()), 3) if len(w) else 0.0, 'avg_loss': round(float(l.mean()), 3) if len(l) else 0.0,
            'total_r': round(float(a.sum()), 2)}


def real_trades(con):
    out = []
    for r in con.execute("SELECT * FROM trades WHERE status='closed' AND strategy NOT LIKE 'manual%' AND initial_risk>0 AND open_price>0"):
        r = dict(r)
        try: feats = json.loads(r.get('features') or '{}')
        except ValueError: feats = {}
        tm = feats.get('time_machine') or {}
        sign = 1 if r['direction'] == 'buy' else -1
        entry, risk = float(r['open_price']), float(r['initial_risk'])
        tp = float(tm.get('tp') or r.get('tp') or 0) or entry + sign * 1.5 * risk
        hold = int(tm.get('hold_minutes') or 60)
        cost = 0.0   # real fills already include the spread
        out.append({'ticket': r['ticket'], 'symbol': r['symbol'], 'direction': r['direction'], 'entry': entry,
                    'stop': entry - sign * risk, 'tp': tp, 'hold': hold, 'cost': cost, 'open_time': r['open_time'],
                    'profit': float(r.get('profit') or 0), 'strategy': r['strategy'], 'row': r, 'feats': feats})
    return out


def bars_after(frame, when, n):
    import pandas as pd
    sub = frame[frame.index > pd.Timestamp(when)].iloc[:n]
    return sub['high'].to_numpy(float), sub['low'].to_numpy(float), sub['close'].to_numpy(float)


def synthetic(frame, samples, rng):
    """Momentum entries: direction of the last 30 minutes, stop 1 ATR(14, M15), target 1.5x, 120 minutes."""
    m15 = frame.resample('15min').agg({'high': 'max', 'low': 'min', 'close': 'last'}).dropna()
    atr = (m15['high'] - m15['low']).rolling(14).mean().reindex(frame.index, method='ffill').to_numpy(float)
    close, high, low = frame['close'].to_numpy(float), frame['high'].to_numpy(float), frame['low'].to_numpy(float)
    trades = []
    idx = rng.integers(400, len(frame) - 200, size=samples * 2)
    for i in idx:
        if len(trades) >= samples: break
        a = atr[i]
        if not np.isfinite(a) or a <= 0: continue
        move = close[i] - close[i - 30]
        if move == 0: continue
        d = 'buy' if move > 0 else 'sell'; sign = 1 if d == 'buy' else -1; e = close[i]
        cost = 0.1 * a
        trades.append({'direction': d, 'entry': e, 'stop': e - sign * a, 'tp': e + sign * 1.5 * a, 'hold': 120, 'cost': cost,
                       'h': high[i + 1:i + 121], 'l': low[i + 1:i + 121], 'c': close[i + 1:i + 121]})
    return trades


def history_hours(frame):
    m15 = frame.resample('15min').agg({'high': 'max', 'low': 'min', 'close': 'last'}).dropna()
    atr = (m15['high'] - m15['low']).rolling(56).mean()
    move = (m15['close'].diff().abs() / atr)
    past = m15['close'].diff(2); ahead = m15['close'].shift(-4) - m15['close']
    follow = (np.sign(past) == np.sign(ahead)).astype(float)
    out = {}
    for h in range(24):
        sel = m15.index.hour == h
        if sel.sum() < 50: continue
        out[str(h)] = {'move_atr': round(float(move[sel].mean()), 3), 'follow': round(float(follow[sel].mean()), 3), 'n': int(sel.sum())}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument('--samples', type=int, default=800); ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args(); started = time.time(); rng = np.random.default_rng(7)
    con = sqlite3.connect(f'file:{DATA / "bot.db"}?mode=ro', uri=True); con.row_factory = sqlite3.Row
    office = Office(DATA, {}); report = {'guard': {}, 'historian': {}, 'accountant': {}}
    frames = {s: f for s in SYMBOLS if (f := m1(s)) is not None}
    print('symbols with one-minute history:', {s: len(f) for s, f in frames.items()})

    # ---- Guard on real trades
    real = []
    for t in real_trades(con):
        f = frames.get(t['symbol'])
        if f is None: continue
        h, l, c = bars_after(f, t['open_time'], t['hold'])
        if len(c) >= t['hold']: real.append({**t, 'h': h, 'l': l, 'c': c})
    synth = [x for s, f in frames.items() for x in synthetic(f, args.samples, rng)]
    print(f'guard replay: {len(real)} real trades with bars, {len(synth)} past moments')
    table = []
    for name, p in variants():
        rr = [replay(t['direction'], t['entry'], t['stop'], t['tp'], t['h'], t['l'], t['c'], t['hold'], t['cost'], p) for t in real]
        sr = [replay(t['direction'], t['entry'], t['stop'], t['tp'], t['h'], t['l'], t['c'], t['hold'], t['cost'], p) for t in synth]
        table.append({'variant': name, 'params': p.__dict__ if p else None, 'real': stats(rr), 'past': stats(sr)})
    base = table[0]
    w = len(real) / (len(real) + 50.0)

    def score(row):
        return (1 - w) * row['past'].get('mean_r', -9) + w * row['real'].get('mean_r', row['past'].get('mean_r', -9))

    locks = [r for r in table[1:] if not r['params']['early_enabled']]
    best_lock = max(locks, key=score)
    same = [r for r in table[1:] if r['params']['early_enabled'] and r['params']['lock_start_r'] == best_lock['params']['lock_start_r']
            and r['params']['lock_keep'] == best_lock['params']['lock_keep']]
    best_early = max(same, key=score) if same else None
    helps = best_early and best_early['past'].get('mean_r', -9) > best_lock['past'].get('mean_r', -9) + 0.01 and \
        (not real or best_early['real'].get('mean_r', -9) > best_lock['real'].get('mean_r', -9) + 0.01)
    chosen = best_early if helps else best_lock
    report['guard'] = {'baseline': base, 'chosen': chosen, 'early_tested': best_early, 'weight_real': round(w, 2),
                       'table': sorted(table, key=score, reverse=True)[:12]}
    cp = chosen['params']
    summary = (f"Mühafizəçi: {chosen['variant']} · keçmiş anlarda {chosen['past'].get('mean_r', 0):+.3f}R (qoruyucusuz {base['past'].get('mean_r', 0):+.3f}R)"
               + (f" · botun {chosen['real']['n']} əməliyyatında {chosen['real'].get('mean_r', 0):+.3f}R (qoruyucusuz {base['real'].get('mean_r', 0):+.3f}R)" if real else ''))
    print(summary)

    # ---- Historian
    for s, f in frames.items(): report['historian'][s] = history_hours(f)

    # ---- Accountant on all past trades
    groups = defaultdict(list); heavy = []
    for t in real_trades(con):
        r = t['row']; sign = 1 if r['direction'] == 'buy' else -1
        rr = sign * (float(r.get('close_price') or r['open_price']) - t['entry']) / float(r['initial_risk'])
        for key in (('simvol', r['symbol']), ('strategiya', r['strategy']), ('saat', r['open_time'][11:13])): groups[key].append(rr)
        sizing = t['feats'].get('sizing') or {}
        money = float(sizing.get('stressed_risk_money') or 0); eq = float(sizing.get('equity') or 0)
        if money and eq and 100 * money / eq > 1.35: heavy.append({'ticket': r['ticket'], 'symbol': r['symbol'], 'risk_pct': round(100 * money / eq, 2)})
    report['accountant'] = {f'{k[0]}:{k[1]}': stats(v) for k, v in sorted(groups.items())}
    report['accountant_heavy'] = heavy

    report['summary'] = summary; report['seconds'] = round(time.time() - started, 1)
    out = ROOT / 'reports' / 'office'; out.mkdir(parents=True, exist_ok=True)
    (out / 'training.json').write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    lines = ['# Ofis təlimi', '', summary, '', '| variant | keçmiş n | keçmiş R | uduş | orta qazanc | orta itki | bot n | bot R |', '|---|---|---|---|---|---|---|---|']
    for r in [base] + report['guard']['table']:
        p_, q_ = r['past'], r['real']
        lines.append(f"| {r['variant']} | {p_.get('n', 0)} | {p_.get('mean_r', 0):+.3f} | {100 * p_.get('win', 0):.0f}% | {p_.get('avg_win', 0):+.2f} | {p_.get('avg_loss', 0):+.2f} | {q_.get('n', 0)} | {q_.get('mean_r', 0):+.3f} |")
    (out / 'training.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines[4:12]))
    if args.dry_run: print('dry-run: nothing written to office.db'); return 0

    g = Guard(office)
    g.learn('lock_start_r', cp['lock_start_r'], 'bazar günü təlimi: ' + chosen['variant'])
    g.learn('lock_keep', cp['lock_keep'], 'bazar günü təlimi: ' + chosen['variant'])
    g.learn('early_enabled', 1.0 if cp['early_enabled'] else 0.0, 'bazar günü təlimi: erkən çıxış ' + ('kömək edir' if helps else 'kömək etmir'))
    if cp['early_enabled']:
        g.learn('early_minutes', cp['early_minutes'], 'bazar günü təlimi'); g.learn('early_exit_r', cp['early_exit_r'], 'bazar günü təlimi')
    office.post('tarixci', 'history_hour', 'all', report['historian'])
    office.post('muhasib', 'accountant_history', 'all', {'groups': report['accountant'], 'heavy': heavy})
    office.post('tedqiqatci', 'training', 'guard', {'summary': summary, 'chosen': chosen['variant'], 'seconds': report['seconds']})
    print(f'written to {office.path} · {report["seconds"]}s')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
