"""Live versus test: are the strategy test's assumptions and results what the bot really gets?

  - execution: real slippage of the bot's fills (recorded per trade) vs the test's slippage points;
  - spread: the broker's live spread by UTC hour (spread_samples) vs the history's spread that hour;
  - results: live R per strategy x symbol (with a 95% interval) vs the test-period expectancy;
  - time machine: what the simulation predicted for the bot's entries vs what came out.
The measured costs can be fed back into the strategy test (run_strategy_test.py --costs).
"""
from __future__ import annotations
from datetime import datetime
import json

import numpy as np
import pandas as pd

from .strategy_test import confidence
from ..strategy_guard import trade_r


def _features(row) -> dict:
    try: return json.loads(row.get('features') or '{}')
    except (TypeError, ValueError): return {}


def execution(trades: list[dict], assumed_points: float) -> dict:
    by = {}
    for t in trades:
        ex = _features(t).get('execution') or {}
        if ex.get('slippage_points') is None: continue
        by.setdefault(t['symbol'], []).append(float(ex['slippage_points']))
    out = {}
    for symbol, values in by.items():
        v = np.array(values)
        out[symbol] = {'trades': int(len(v)), 'median_points': float(np.median(v)), 'mean_points': float(v.mean()),
                       'p90_points': float(np.percentile(v, 90)), 'assumed_points': float(assumed_points),
                       'worse_than_assumed': bool(np.median(v) > assumed_points)}
    return out


def spread_ratio(live: pd.DataFrame, history_spread_by_hour: dict[str, pd.Series], test_mult: float) -> dict:
    """live: columns symbol, hour_utc, spread_price. history: symbol -> median spread PRICE by hour.
    Ratio > test_mult means the test assumed cheaper trading than the broker really gives."""
    out = {}
    for symbol, part in live.groupby('symbol'):
        hist = history_spread_by_hour.get(symbol)
        if hist is None or hist.empty: continue
        live_by_hour = part.groupby('hour_utc')['spread_price'].median()
        common = [h for h in live_by_hour.index if h in hist.index and hist[h] > 0]
        if not common: continue
        ratios = np.array([live_by_hour[h] / hist[h] for h in common])
        out[symbol] = {'hours': len(common), 'samples': int(len(part)), 'median_ratio': float(np.median(ratios)),
                       'worst_hour_ratio': float(ratios.max()), 'test_mult': float(test_mult),
                       'suggested_mult': round(max(1.0, float(np.percentile(ratios, 75))), 2)}
    return out


def results(trades: list[dict], test_expectancy: dict[tuple, float], min_trades: int = 20) -> list[dict]:
    groups = {}
    for t in trades:
        r = trade_r(t)
        if r is None or str(t.get('strategy') or '').startswith('manual'): continue
        groups.setdefault((t['strategy'], t['symbol']), []).append(r)
    out = []
    for (strategy, symbol), values in sorted(groups.items()):
        v = np.array(values); conf = confidence(v); expected = test_expectancy.get((strategy, symbol))
        if len(v) < min_trades: verdict = 'az məlumat'
        elif expected is None: verdict = 'testdə yoxdur'
        elif conf['ci_high'] is not None and conf['ci_high'] < expected: verdict = 'canlı testdən PİSDİR'
        elif conf['ci_low'] is not None and conf['ci_low'] > expected: verdict = 'canlı testdən yaxşıdır'
        else: verdict = 'uyğundur'
        out.append({'strategy': strategy, 'symbol': symbol, 'trades': int(len(v)), 'live_r': float(v.mean()), 'ci_low': conf['ci_low'],
                    'ci_high': conf['ci_high'], 'test_r': expected, 'verdict': verdict})
    return out


def time_machine(predictions: list[dict], trades: list[dict]) -> dict:
    """Bot predictions (simulations.jsonl, source=bot, entry went ahead) matched to the trade opened within 10 minutes."""
    opened = sorted(((datetime.fromisoformat(str(t['open_time']).replace('Z', '+00:00')), t) for t in trades if t.get('open_time')), key=lambda x: x[0])
    pairs = []
    for p in predictions:
        if p.get('source') != 'bot' or p.get('action') == 'skip' or p.get('expectancy_r') is None: continue
        try: at = datetime.fromisoformat(p['time'])
        except (KeyError, ValueError): continue
        match = next((t for when, t in opened if t['symbol'] == p.get('broker') and t['direction'] == p.get('direction')
                      and 0 <= (when - at).total_seconds() <= 600 and t.get('status') == 'closed'), None)
        r = trade_r(match) if match else None
        if r is not None: pairs.append((float(p['expectancy_r']), float(r)))
    if len(pairs) < 10: return {'pairs': len(pairs), 'enough': False}
    pred, real = np.array(pairs).T
    order = np.argsort(pred); thirds = np.array_split(order, 3)
    return {'pairs': len(pairs), 'enough': True, 'mean_predicted': float(pred.mean()), 'mean_real': float(real.mean()),
            'correlation': float(np.corrcoef(pred, real)[0, 1]) if pred.std() > 0 and real.std() > 0 else None,
            'by_third': [{'predicted': float(pred[i].mean()), 'real': float(real[i].mean()), 'n': int(len(i))} for i in thirds]}


def costs_file(execution_out: dict, spread_out: dict, default_points: float, default_mult: float) -> dict:
    """Per-symbol costs for run_strategy_test.py --costs (only symbols with enough live evidence change)."""
    symbols = set(execution_out) | set(spread_out); out = {}
    for s in symbols:
        ex = execution_out.get(s, {}); sp = spread_out.get(s, {})
        points = max(default_points, ex['median_points']) if ex.get('trades', 0) >= 20 else default_points
        mult = max(default_mult, sp['suggested_mult']) if sp.get('samples', 0) >= 500 else default_mult
        out[s] = {'slippage_points': round(float(points), 2), 'spread_mult': round(float(mult), 2)}
    return out
