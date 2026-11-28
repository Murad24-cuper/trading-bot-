"""Apply the strategy decision from the 18 Nov 2026 long-history tests to config.yaml.

Walk-forward, exit grid and the strategy test agreed: these strategies lose on every symbol after
costs, so they stop opening trades; the few with a weak positive result stay on, limited to the
symbols where they were positive. Comment-preserving text edit of the `strategies:` section only;
a backup copy is written next to the file first. Idempotent.

Usage:  python scripts/apply_test_decision.py [path/to/config.yaml]
"""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
import shutil
import sys

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass

OFF = ['trend_pullback', 'mean_reversion', 'session_breakout', 'opening_range_breakout',
       'vwap_reversion', 'index_pullback_200d', 'breakout']
ONLY = {'donchian_breakout': ['GOLD'], 'ts_momentum': ['GOLD'], 'volatility_scalp': ['US500', 'GOLD']}


def _block(lines: list[str], name: str) -> tuple[int, int] | None:
    """Line range [start, end) of `  name:` inside the top-level `strategies:` section."""
    if 'strategies:' not in lines:
        return None
    top = lines.index('strategies:')
    end_section = len(lines)
    for i in range(top + 1, len(lines)):
        if lines[i] and not lines[i][0].isspace() and not lines[i].startswith('#'):
            end_section = i
            break
    start = None
    for i in range(top + 1, end_section):
        head = lines[i].split('#')[0].rstrip()
        is_key = lines[i].startswith('  ') and not lines[i].startswith('   ') and head.endswith(':')
        if start is None and head == f'  {name}:':
            start = i
        elif start is not None and is_key:
            return start, i
    return (start, end_section) if start is not None else None


def _set(lines: list[str], name: str, key: str, value: str, note: str) -> bool:
    found = _block(lines, name)
    if not found:
        return False
    start, end = found
    new = f'    {key}: {value}'
    for i in range(start + 1, end):
        if lines[i].startswith(f'    {key}:'):
            if lines[i].split('#')[0].strip() == new.strip():
                return False
            lines[i] = f'{new}{" " * max(1, 32 - len(new))}# {note}'
            return True
    lines.insert(start + 1, f'{new}{" " * max(1, 32 - len(new))}# {note}')
    return True


def apply(text: str) -> tuple[str, list[str]]:
    lines = text.split('\n')
    changes = []
    for name in OFF:
        if _set(lines, name, 'enabled', 'false', 'Test 18.11.2026: loses after costs on every symbol'):
            changes.append(f'{name}: enabled false')
    for name, symbols in ONLY.items():
        value = '[' + ', '.join(symbols) + ']'
        if _set(lines, name, 'symbols', value, 'Test 18.11.2026: only where the result was positive'):
            changes.append(f'{name}: symbols {value}')
    return '\n'.join(lines), changes


def main() -> int:
    path = Path(sys.argv[1] if len(sys.argv) > 1 else 'config.yaml')
    text = path.read_text(encoding='utf-8')
    new, changes = apply(text)
    if not changes:
        print('Nothing to change: the decision is already applied.')
        return 0
    backup = path.with_name(f'{path.name}.bak-{datetime.now():%Y%m%d-%H%M%S}')
    shutil.copy2(path, backup)
    path.write_text(new, encoding='utf-8')
    import yaml
    cfg = yaml.safe_load(new)['strategies']
    print(f'Backup: {backup}')
    for line in changes:
        print('changed:', line)
    print('Enabled now:', ', '.join(f"{k}{cfg[k].get('symbols') or ''}" for k, v in cfg.items() if v.get('enabled')))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
