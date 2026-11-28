import importlib.util
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def _mod():
    spec = importlib.util.spec_from_file_location('apply_risk_cap', ROOT / 'scripts' / 'apply_risk_cap.py')
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def test_risk_cap_is_idempotent_and_keeps_comments():
    text = (ROOT / 'tests' / 'fixtures' / 'default_config.yaml').read_text(encoding='utf-8')
    new, changes = _mod().apply(text)
    cfg = yaml.safe_load(new)
    assert float(cfg['demo_risk']['brain_max_risk_pct']) == 1.0
    assert float(cfg['strategy_guard']['max_weight_demo']) == 1.0
    assert _mod().apply(new) == (new, [])
    assert new.count('#') == text.count('#') + (1 if any('added' in c for c in changes) else 0)
    old = yaml.safe_load(text)
    for key in ('risk', 'scanner', 'time_machine'): assert cfg.get(key) == old.get(key)
