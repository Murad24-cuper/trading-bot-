"""One-off: remove config.yaml keys that no code reads any more (left from the retired brain training and old
scanner/news/cost options). Text edit, so every other line and comment stays; writes
config.yaml.bak-deadkeys-<time> first; a second run changes nothing. Usage: python scripts/remove_dead_config.py [--dry-run]"""
from __future__ import annotations

import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEAD = {
    'scanner': ('full_rotation_seconds',),
    'news': ('calendar_filename',),
    'cost_model': ('default_commission_per_lot',),
    'self_learning': ('retrain_hour_utc',),
    'brain': ('max_symbols', 'max_reference_situations', 'acceptance', 'universe_quotas', 'pca_components', 'max_reference_memory_mb',
              'ood_percentile', 'purge_gap_minutes', 'sample_every_minutes', 'rounds', 'weekend_memory_file', 'retrain_day_utc'),
}


def _indent(line: str) -> int: return len(line) - len(line.lstrip(' '))


def apply(text: str) -> tuple[str, list[str]]:
    lines = text.splitlines(keepends=True); removed = []
    for section, keys in DEAD.items():
        start = next((i for i, l in enumerate(lines) if re.match(rf'^{section}:\s*(#.*)?$', l.rstrip('\n'))), None)
        if start is None: continue
        end = next((i for i in range(start + 1, len(lines)) if lines[i].strip() and not lines[i].startswith((' ', '#'))), len(lines))
        i = start + 1
        while i < end:
            m = re.match(r'^(\s+)([A-Za-z0-9_]+):', lines[i])
            if m and m.group(2) in keys and len(m.group(1)) == min(_indent(l) for l in lines[start + 1:end] if l.strip() and not l.lstrip().startswith('#')):
                j = i + 1; base = _indent(lines[i])
                while j < end and (not lines[j].strip() or _indent(lines[j]) > base) and not (lines[j].strip() and _indent(lines[j]) <= base): j += 1
                while j > i + 1 and not lines[j - 1].strip(): j -= 1          # keep blank lines that separate sections
                removed.append(f'{section}.{m.group(2)}'); del lines[i:j]; end -= j - i; continue
            i += 1
    return ''.join(lines), removed


def main() -> int:
    path = ROOT / 'config.yaml'; old = path.read_text(encoding='utf-8')
    new, removed = apply(old)
    import yaml
    a, b = yaml.safe_load(old), yaml.safe_load(new)
    for section, keys in DEAD.items():
        if section in a:
            assert {k: v for k, v in a[section].items() if k not in keys} == b.get(section), section
    assert {k: v for k, v in a.items() if k not in DEAD} == {k: v for k, v in b.items() if k not in DEAD}
    print('\n'.join(f'removed {r}' for r in removed) or 'nothing to change')
    if removed and '--dry-run' not in sys.argv:
        backup = path.with_name(f'config.yaml.bak-deadkeys-{datetime.now(timezone.utc):%Y%m%d_%H%M%S}')
        shutil.copy2(path, backup); path.write_text(new, encoding='utf-8'); print('backup', backup.name)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
