"""Walk-forward test on the strategy-test results: every year is chosen ONLY from the years before it.

  1) Strategy selection: each year keep the strategy x symbol x session (best exit variant / MTF filter)
     that was positive, with >= --min-trades trades and chance of luck <= --max-chance in the previous
     --lookback years; trade only those in that year.
  2) Stop/target/time: if scripts/run_exit_grid.py has run, each year use the grid setting that was
     best in the previous years, versus keeping today's setting.

  python scripts/walk_forward.py
  python scripts/walk_forward.py --lookback 4 --min-trades 80

Writes reports/strategy_test/walk_forward.json and walk_forward.md. Nothing in the bot changes.
"""
from __future__ import annotations
import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):  # Windows konsolu (cp1252) Azərbaycan hərflərində çökməsin
    try:
        _stream.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
from datetime import datetime, timezone
from pathlib import Path
import argparse
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd

from src.config import load_settings
from src.research import walk_forward as wf


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--lookback', type=int, default=3); parser.add_argument('--min-trades', type=int, default=60)
    parser.add_argument('--max-chance', type=float, default=0.20)
    args = parser.parse_args()
    settings = load_settings(require_credentials=False); config = settings.config
    folder = settings.root / 'reports/strategy_test'
    if not (folder / 'trades.parquet').is_file(): print('Əvvəlcə scripts/run_strategy_test.py'); return 1
    trades = pd.read_parquet(folder / 'trades.parquet')
    report = {'built_at_utc': datetime.now(timezone.utc).isoformat(),
              'strategy': wf.strategy_walk_forward(wf.long_table(trades), args.lookback, args.min_trades, args.max_chance)}
    grid_path = folder / 'exit_grid_trades.parquet'
    report['exit'] = None
    if grid_path.is_file():
        import importlib.util
        spec = importlib.util.spec_from_file_location('run_exit_grid', Path(__file__).with_name('run_exit_grid.py'))
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        risk = config['risk']
        current = (float(risk['sl_move_mult']), round(float(risk['tp_move_mult']) / float(risk['sl_move_mult']), 2), int(risk.get('max_hold_minutes', 30)))
        report['exit'] = wf.exit_walk_forward(pd.read_parquet(grid_path), module.GRID, current, args.lookback, args.min_trades)
        report['current_exit'] = list(current)
    (folder / 'walk_forward.json').write_text(json.dumps(report, indent=2, default=str), encoding='utf-8')
    (folder / 'walk_forward.md').write_text(render(report, args), encoding='utf-8')
    print(render(report, args))
    return 0


def render(report: dict, args) -> str:
    f = lambda v: '–' if v is None else f'{v:+.3f}'
    ci = lambda m: '–' if m.get('ci_low') is None else f"{m['ci_low']:+.3f}…{m['ci_high']:+.3f}{' ✓' if m['ci_low'] > 0 else ''}"
    s = report['strategy']; t = s['total']; b = s['baseline_total']
    lines = ['# Walk-forward test', '',
             f"Hər il üçün seçim YALNIZ əvvəlki {s['lookback_years']} ilə görə edilib, sonra həmin ildə yoxlanılıb. "
             f"Seçim şərti: müsbət, ≥{args.min_trades} ticarət, şans ehtimalı ≤{args.max_chance:.0%}.", '',
             '## 1. Strategiya seçimi', '',
             f"**Cəmi (bütün illər, nümunədən kənar):** {t['trades']} ticarət, orta {f(t['expectancy_r'])}R, 95% interval {ci(t)}.",
             f"Müqayisə üçün, hamısını seçmədən ticarət etsəydik: {b['trades']} ticarət, orta {f(b['expectancy_r'])}R.", '',
             '| İl | Seçilən birləşmə | Ticarət | Cəmi R | Orta R | 95% interval | Hamısı (orta R) |', '|---|---:|---:|---:|---:|---|---:|']
    for y in s['years']:
        lines.append(f"| {y['year']} | {y['selected']} | {y['trades']} | {y['total_r']:+.1f} | {f(y['expectancy_r'])} | {ci(y)} | {f(y['baseline_expectancy_r'])} |")
    stable = [(k, v) for k, v in s['pick_counts'].items() if v >= 2][:15]
    lines += ['', 'Ən çox təkrar seçilənlər (neçə il seçilib): ' + ('; '.join(f'{k} ({v})' for k, v in stable) if stable else 'heç biri iki il seçilməyib (sabit qazanc yoxdur)'), '']
    if report.get('exit'):
        lines += ['## 2. Stop / hədəf / vaxt', '', f"İndiki ayar: {report['current_exit']}. Hər il əvvəlki illərdə ən yaxşı olan ayar götürülüb.", '',
                  '| Strategiya | Simvol | Walk-forward orta R (n) | 95% interval | İndiki ayar orta R (n) | Ayar neçə dəfə dəyişdi | Son seçim |', '|---|---|---:|---|---:|---:|---|']
        for r in sorted(report['exit'], key=lambda r: -(r['walk_forward']['expectancy_r'] or -9)):
            w, c = r['walk_forward'], r['current']
            lines.append(f"| {r['strategy']} | {r['symbol']} | {f(w['expectancy_r'])} ({w['trades']}) | {ci(w)} | "
                         f"{'–' if not c else f(c['expectancy_r']) + ' (' + str(c['trades']) + ')'} | {r['distinct_choices']} / {r['years']} | {r['last_choice']} |")
        lines += ['', 'Ayar tez-tez dəyişirsə (məsələn 5/6), "ən yaxşı ayar" əslində təsadüfdür; sabit qalanlar etibarlıdır.']
    else:
        lines += ['## 2. Stop / hədəf / vaxt', '', 'scripts/run_exit_grid.py hələ işlədilməyib.']
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    raise SystemExit(main())
