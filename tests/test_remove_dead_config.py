import importlib.util
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def _mod():
    spec = importlib.util.spec_from_file_location('remove_dead_config', ROOT / 'scripts' / 'remove_dead_config.py')
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def test_dead_keys_go_and_everything_else_stays():
    text = ('scanner:\n  top_movers: 40\n  full_rotation_seconds: 60   # old\n  min_score: 0\n\n'
            'brain:\n  enabled: false\n  acceptance:\n    min_symbols: 7\n    min_trades: 10\n  rounds: 3\n  shadow: true\n'
            'news:\n  enabled: true  # keep\n  calendar_filename: calendar_events.csv\n')
    new, removed = _mod().apply(text)
    cfg = yaml.safe_load(new)
    assert cfg == {'scanner': {'top_movers': 40, 'min_score': 0}, 'brain': {'enabled': False, 'shadow': True}, 'news': {'enabled': True}}
    assert sorted(removed) == ['brain.acceptance', 'brain.rounds', 'news.calendar_filename', 'scanner.full_rotation_seconds']
    assert '# keep' in new and _mod().apply(new) == (new, [])
