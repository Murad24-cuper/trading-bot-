"""The Guard's rules as plain functions, shared by the live agent, its Sunday training and the Accountant's grading.

Profit lock: once the best favourable move reaches `lock_start_r`, the stop goes to keep `lock_keep` of that best
move (never below the entry plus costs) and only ever tightens. Early exit: a trade that after `early_minutes` never
went `early_peak_max` R in favour and now stands at `early_exit_r` or worse is closed before its stop.
Replays are conservative: inside one bar the stop is checked before the target, and a stop moved by a bar only
counts from the next bar."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class GuardParams:
    lock_start_r: float = 0.5
    lock_keep: float = 0.5
    early_enabled: bool = False
    early_minutes: float = 20.0
    early_exit_r: float = -0.5
    early_peak_max: float = 0.2
    min_step_r: float = 0.05


def lock_stop(direction: str, entry: float, risk: float, peak_r: float, cost: float, p: GuardParams) -> float | None:
    """Stop price that keeps lock_keep of the best move, or None while the lock is not due."""
    if risk <= 0 or peak_r < p.lock_start_r: return None
    keep = max(p.lock_keep * peak_r * risk, max(cost, 0.0))
    return entry + keep if direction == 'buy' else entry - keep


def guard_action(direction: str, entry: float, current: float, risk: float, peak_r: float, age_minutes: float,
                 stop: float, cost: float, p: GuardParams) -> tuple[str, float | None, str] | None:
    """('lock', new_stop, why) / ('exit', None, why) / None. Pure: the caller acts."""
    if risk <= 0 or not math.isfinite(current): return None
    sign = 1.0 if direction == 'buy' else -1.0
    current_r = sign * (current - entry) / risk; peak_r = max(peak_r, current_r)
    target = lock_stop(direction, entry, risk, peak_r, cost, p)
    if target is not None:
        tighter = (target - stop) * sign > p.min_step_r * risk if stop else True
        protective = (current - target) * sign > 0
        if tighter and protective:
            return 'lock', target, f'ən yaxşı +{peak_r:.2f}R idi: stop +{sign * (target - entry) / risk:.2f}R-ə çəkilir'
    if p.early_enabled and age_minutes >= p.early_minutes and peak_r < p.early_peak_max and current_r <= p.early_exit_r:
        return 'exit', None, f'{age_minutes:.0f} dəqiqədə xeyrə getmədi (ən yaxşı {peak_r:+.2f}R), indi {current_r:+.2f}R: stopu gözləmədən bağlanır'
    return None


def replay(direction: str, entry: float, stop: float, target: float, high: np.ndarray, low: np.ndarray, close: np.ndarray,
           hold_bars: int, cost: float, p: GuardParams | None) -> float | None:
    """Result in R (after `cost`, a price distance) of one trade over one-minute bars starting after entry.
    p=None replays without the guard. None when the bars do not cover the hold."""
    risk = abs(entry - stop)
    if risk <= 0 or len(close) < 1: return None
    sign = 1.0 if direction == 'buy' else -1.0
    sl = stop; peak = 0.0; n = min(hold_bars, len(close))
    for i in range(n):
        adverse = low[i] if sign > 0 else high[i]; favour = high[i] if sign > 0 else low[i]
        if (adverse - sl) * sign <= 0: return sign * (sl - entry) / risk - cost / risk
        if (favour - target) * sign >= 0: return sign * (target - entry) / risk - cost / risk
        peak = max(peak, sign * (favour - entry) / risk)
        if p is not None:
            act = guard_action(direction, entry, close[i], risk, peak, i + 1, sl, cost, p)
            if act and act[0] == 'lock': sl = act[1]
            elif act and act[0] == 'exit': return sign * (close[i] - entry) / risk - cost / risk
    if n < hold_bars: return None
    return sign * (close[n - 1] - entry) / risk - cost / risk
