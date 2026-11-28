"""Honesty checks of the strategy test (after Freqtrade's lookahead-analysis / recursive-analysis).

Look-ahead: a decision at time t must not change when bars AFTER t exist. For sampled signals the
live strategy is evaluated twice on data that starts at the same place: once with data ending at t,
once with 30 more days after t. Any difference means some indicator or pre-computed column used
the future.

Recursion (warm-up): EMA/ATR-style indicators depend on how many candles they start from. The same
decision is evaluated with the normal candle count and with four times as many. Many differences mean
the live results depend on `scanner.candle_count`, so the test and the live bot can disagree.
"""
from __future__ import annotations
import math

import numpy as np
import pandas as pd

from . import strategy_test as st
from ..strategies import REGISTRY

DAY = 86_400_000_000_000


def signal_key(signal) -> tuple | None:
    if signal is None: return None
    r = lambda v: None if v is None else round(float(v), 6)
    return (signal.direction, r(signal.entry_hint), r(signal.sl_price), r(signal.tp_price))


def evaluate(data: st.SymbolData, strategy_name: str, params: dict, timeframes: list, decision_ns: int, counts: dict):
    """The live strategy's signal at one decision time (fresh strategy object and indicator memo)."""
    st.install_memo(); st._MEMO.clear()
    strategy = REGISTRY[strategy_name](params)
    needed = sorted(set(timeframes) | {'M1', 'M5', 'M15'})
    candles = st._windows(data, decision_ns, needed, counts)
    if any(tf not in candles for tf in strategy.required_timeframes if tf in st.TF_MINUTES): return None
    return strategy.generate_signal(data.symbol, candles)


def _slice(frames: dict, start_ns: int, end_ns: int) -> dict:
    lo, hi = pd.Timestamp(start_ns, tz='UTC'), pd.Timestamp(end_ns, tz='UTC')
    return {tf: frames[tf][(frames[tf].index >= lo) & (frames[tf].index < hi)] for tf in ('M1', 'M5', 'M15')}


def check_symbol(base_frames: dict, symbol: str, specs: dict, strategy_name: str, params: dict, timeframes: list,
                 decisions: list[int], counts: dict, scalp_params: dict | None = None,
                 history_days: int = 60, future_days: int = 30) -> dict:
    """Look-ahead and recursion verdict for one strategy x symbol on the given decision times."""
    future_diff, recursive_diff, checked, examples = 0, 0, 0, []
    long_counts = {tf: int(n) * 4 for tf, n in counts.items()}
    for t in decisions:
        start = t - history_days * DAY
        past = st.build_symbol_data(symbol, _slice(base_frames, start, t), specs, scalp_params)
        with_future = st.build_symbol_data(symbol, _slice(base_frames, start, t + future_days * DAY), specs, scalp_params)
        a = signal_key(evaluate(past, strategy_name, params, timeframes, t, counts))
        b = signal_key(evaluate(with_future, strategy_name, params, timeframes, t, counts))
        c = signal_key(evaluate(with_future, strategy_name, params, timeframes, t, long_counts))
        checked += 1
        if a != b:
            future_diff += 1
            if len(examples) < 3: examples.append({'time': pd.Timestamp(t, tz='UTC').isoformat(), 'without_future': a, 'with_future': b})
        if b != c: recursive_diff += 1
    return {'strategy': strategy_name, 'symbol': symbol, 'checked': checked,
            'lookahead_differences': future_diff, 'recursive_differences': recursive_diff,
            'recursive_share': (recursive_diff / checked) if checked else None,
            'lookahead_ok': future_diff == 0, 'recursive_ok': (recursive_diff / checked <= 0.10) if checked else None,
            'examples': examples}


def sample_decisions(rows: list[dict], n: int, seed: int = 3) -> list[int]:
    """Up to n signal times, spread over the period (rows from strategy_test.run_task)."""
    times = sorted({int(r['decision_ns']) for r in rows})
    if len(times) <= n: return times
    rng = np.random.default_rng(seed)
    return sorted(int(x) for x in rng.choice(times, n, replace=False))
