import importlib.util
from pathlib import Path
from types import SimpleNamespace

import yaml

from src.scanner import symbol_allowed
from src.strategies import load_strategies

ROOT = Path(__file__).resolve().parents[1]


def _script():
    spec = importlib.util.spec_from_file_location('apply_test_decision', ROOT / 'scripts' / 'apply_test_decision.py')
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def test_symbol_allowed_uses_logical_names_and_aliases():
    cfg = {'universe': {'symbol_aliases': {'US500': ['US500Cash', 'SPX500'], 'GOLD': ['GOLDmicro']}}}
    limited = SimpleNamespace(allowed_symbols=['US500', 'GOLD'])
    assert symbol_allowed(limited, 'US500Cash', cfg)
    assert symbol_allowed(limited, 'GOLDmicro', cfg)
    assert symbol_allowed(limited, 'GOLD', cfg)
    assert not symbol_allowed(limited, 'US100Cash', cfg)
    assert symbol_allowed(SimpleNamespace(allowed_symbols=[]), 'US100Cash', cfg)
    assert symbol_allowed(SimpleNamespace(), 'US100Cash', cfg)


def test_apply_decision_is_idempotent_and_keeps_comments():
    mod = _script()
    text = (ROOT / 'tests' / 'fixtures' / 'default_config.yaml').read_text(encoding='utf-8')
    new, changes = mod.apply(text)
    assert changes
    again, more = mod.apply(new)
    assert more == [] and again == new
    cfg = yaml.safe_load(new)
    enabled = {k for k, v in cfg['strategies'].items() if v.get('enabled')}
    assert enabled == {'volatility_scalp', 'donchian_breakout', 'ts_momentum'}
    assert cfg['strategies']['ts_momentum']['symbols'] == ['GOLD']
    assert cfg['strategies']['volatility_scalp']['symbols'] == ['US500', 'GOLD']
    assert '# Short-term movement measurement for ranking' in new  # untouched comment elsewhere
    loaded = {s.name: s.allowed_symbols for s in load_strategies(SimpleNamespace(config=cfg))}
    assert loaded == {'volatility_scalp': ['US500', 'GOLD'], 'donchian_breakout': ['GOLD'], 'ts_momentum': ['GOLD']}
