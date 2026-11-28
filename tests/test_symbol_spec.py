import math
from collections import namedtuple
from types import SimpleNamespace as NS
from unittest.mock import MagicMock

import numpy as np

from src.symbol_spec import distance_to_money, money_per_price, tick_size, tick_value

Info = namedtuple('Info', 'trade_tick_size trade_tick_value trade_tick_value_profit trade_tick_value_loss trade_contract_size')


def test_kinds_fall_through_in_their_own_order():
    spec = {'trade_tick_size': 0.01, 'trade_tick_value': 1.0, 'trade_tick_value_loss': 1.2, 'trade_tick_value_profit': 0.9}
    assert tick_value(spec, 'loss') == 1.2 and tick_value(spec, 'profit') == 0.9 and tick_value(spec, 'plain') == 1.0
    assert money_per_price(spec) == 120.0 and math.isclose(distance_to_money(spec, -2.0, 0.5), 120.0)


def test_zero_nan_and_text_fields_are_skipped():
    spec = {'trade_tick_size': 0, 'tick_size': '0.01', 'trade_tick_value_loss': float('nan'), 'trade_tick_value': 0, 'tick_value': 2}
    assert tick_size(spec) == 0.01 and tick_value(spec, 'loss') == 2.0
    assert tick_value({}, 'loss') == 0.0 and money_per_price({}) == 0.0 and money_per_price(None) == 0.0
    assert tick_value({'trade_tick_value': True}) == 0.0                            # a flag is not a value


def test_contract_fallback_only_when_asked():
    spec = {'trade_tick_size': 0.01, 'trade_contract_size': 100}
    assert tick_value(spec) == 0.0 and tick_value(spec, contract_fallback=True) == 1.0


def test_mt5_objects_numpy_and_mocks():
    info = Info(0.01, 1.0, 1.0, 1.1, 100.0)
    assert tick_size(info) == 0.01 and tick_value(info, 'loss') == 1.1
    assert tick_value(NS(trade_tick_value=np.float64(3.0)), 'plain') == 3.0 and tick_size({'trade_tick_size': np.int64(1)}) == 1.0
    mock = MagicMock(); mock.trade_tick_size = 0; mock.trade_tick_value = 1.0
    assert tick_size(mock) == 0.0                                                    # a mock attribute is not a number
