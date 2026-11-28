"""One-off: cap DEMO risk at 1% per trade (brain range 1.0-1.0, strategy guard weight at most 1.0 on DEMO).

Edits config.yaml as text so every comment stays; writes config.yaml.bak-riskcap-<time> first.
Run twice: the second run changes nothing. Usage: python scripts/apply_risk_cap.py [--dry-run]"""
from __future__ import annotations

import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def apply(text: str) -> tuple[str, list[str]]:
    changes = []
    block = re.search(r'(?m)^demo_risk:.*\n((?:[ \t]+.*\n|\n)*)', text)
    if not block: raise SystemExit('demo_risk section not found')
    body = block.group(1)
    new_body, n = re.subn(r'(?m)^(\s+brain_max_risk_pct:\s*)([0-9.]+)', lambda m: m.group(1) + '1.0' if float(m.group(2)) != 1.0 else m.group(0), body, count=1)
    if n == 0: raise SystemExit('demo_risk.brain_max_risk_pct not found')
    if new_body != body: changes.append('demo_risk.brain_max_risk_pct -> 1.0')
    text = text[:block.start(1)] + new_body + text[block.end(1):]
    guard = re.search(r'(?m)^strategy_guard:.*\n', text)
    if not guard: raise SystemExit('strategy_guard section not found')
    rest = text[guard.end():]
    section = re.match(r'((?:[ \t]+.*\n)*)', rest).group(1)
    m = re.search(r'(?m)^(\s+max_weight_demo:\s*)([0-9.]+)', section)
    if m:
        if float(m.group(2)) != 1.0:
            section = section[:m.start(2)] + '1.0' + section[m.end(2):]; changes.append('strategy_guard.max_weight_demo -> 1.0')
    else:
        section += '  max_weight_demo: 1.0            # DEMO: a winning pair is not sized above the base 1% risk\n'
        changes.append('strategy_guard.max_weight_demo: 1.0 added')
    text = text[:guard.end()] + section + rest[len(re.match(r'((?:[ \t]+.*\n)*)', rest).group(1)):]
    return text, changes


def main() -> int:
    path = ROOT / 'config.yaml'
    old = path.read_text(encoding='utf-8')
    new, changes = apply(old)
    import yaml
    cfg = yaml.safe_load(new)
    assert float(cfg['demo_risk']['brain_max_risk_pct']) == 1.0 and float(cfg['strategy_guard']['max_weight_demo']) == 1.0
    print('\n'.join(changes) or 'nothing to change')
    if changes and '--dry-run' not in sys.argv:
        backup = path.with_name(f'config.yaml.bak-riskcap-{datetime.now(timezone.utc):%Y%m%d_%H%M%S}')
        shutil.copy2(path, backup); path.write_text(new, encoding='utf-8'); print('backup', backup.name)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
