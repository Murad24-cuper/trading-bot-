"""One place that turns a broker symbol specification into money: tick size, tick value and money per price unit.

A specification is either a dict (cached broker specs, `symbol_info()._asdict()`) or an MT5 SymbolInfo object.
Every reader falls through the same keys in the same order and skips missing, zero or non-finite values, so a
broken field never silently sizes a trade with 0 or NaN.

  kind 'loss'   - what a losing move costs (risk sizing, stops): trade_tick_value_loss first
  kind 'profit' - what a winning move earns (targets): trade_tick_value_profit first
  kind 'plain'  - the broker's generic tick value (costs, spread money)"""
from __future__ import annotations

import math
import numbers
from typing import Any

TICK_SIZE = ('trade_tick_size', 'tick_size')
TICK_VALUE = {
    'loss': ('trade_tick_value_loss', 'trade_tick_value', 'tick_value'),
    'profit': ('trade_tick_value_profit', 'trade_tick_value', 'tick_value', 'trade_tick_value_loss'),
    'plain': ('trade_tick_value', 'tick_value', 'trade_tick_value_profit', 'trade_tick_value_loss'),
}
CONTRACT = ('trade_contract_size', 'contract_size')


def _as_mapping(spec: Any) -> dict | None:
    """A dict view of a specification: the dict itself, `_asdict()` of an MT5 SymbolInfo, else None (read attributes)."""
    if spec is None or isinstance(spec, dict): return spec
    if hasattr(spec, '_asdict'):
        try:
            out = spec._asdict()
            if isinstance(out, dict): return out
        except Exception: pass
    return None


def first_positive(spec: Any, keys: tuple[str, ...]) -> float:
    """The first of `keys` holding a finite number above zero, else 0.0. Only numbers (or numeric text) count."""
    mapping = _as_mapping(spec)
    for key in keys:
        raw = mapping.get(key) if mapping is not None else getattr(spec, key, None) if spec is not None else None
        if isinstance(raw, bool) or not isinstance(raw, (numbers.Real, str)): continue
        try: value = float(raw)
        except ValueError: continue
        if math.isfinite(value) and value > 0: return value
    return 0.0


def tick_size(spec: Any, extra: tuple[str, ...] = ()) -> float:
    return first_positive(spec, TICK_SIZE + tuple(extra))


def tick_value(spec: Any, kind: str = 'loss', contract_fallback: bool = False) -> float:
    """Money per tick per lot. contract_fallback: when no tick value is known, contract size × tick size
    (the value for a quote-currency = account-currency symbol)."""
    value = first_positive(spec, TICK_VALUE[kind])
    if value <= 0 and contract_fallback:
        contract, size = first_positive(spec, CONTRACT), tick_size(spec)
        if contract > 0 and size > 0: value = contract * size
    return value


def money_per_price(spec: Any, kind: str = 'loss', contract_fallback: bool = False) -> float:
    """Money for a 1.0 price move with 1 lot; 0.0 when the specification cannot say."""
    size, value = tick_size(spec), tick_value(spec, kind, contract_fallback)
    return value / size if size > 0 and value > 0 else 0.0


def distance_to_money(spec: Any, distance: float, volume: float, kind: str = 'loss') -> float:
    """Money for a price distance at `volume` lots; 0.0 when the specification cannot say."""
    return abs(float(distance)) * money_per_price(spec, kind) * float(volume)
