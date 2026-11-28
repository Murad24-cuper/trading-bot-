"""Is the strategy test honest? Look-ahead and warm-up (recursion) check of every strategy x symbol.

For signals of the last months the live strategy is evaluated (1) on data ending at the decision,
(2) on the same data plus 30 days after it, (3) like (2) with four times as many candles.
(1) != (2): the decision used the future (look-ahead) -> that strategy's test result is not valid.
(2) != (3) in more than 10% of cases: results depend on the candle count (warm-up).

  python scripts/check_lookahead.py --workers 8
  python scripts/check_lookahead.py --strategies trend_pullback --symbols GOLD --samples 20

Writes reports/strategy_test/lookahead.json and lookahead.md. Nothing in the bot changes.
"""
from __future__ import annotations
import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):  # Windows konsolu (cp1252) Azərbaycan hərflərində çökməsin
    try:
        _stream.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import argparse
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd

from src.config import load_settings
from src.external_history import research_history_dir
from src.research import lookahead as la
from src.research import strategy_test as st
from src.strategies import REGISTRY


def _job(job):
    history, symbol, specs, spread_mult, scalp_params, strategies, config, months, samples = job
    base = st.read_frames(Path(history), symbol, spread_mult)
    end = base['M15'].index.max(); start = end - pd.Timedelta(days=30 * months)
    recent = st.build_symbol_data(symbol, la._slice(base, (start - pd.Timedelta(days=60)).value, end.value + 1), specs, scalp_params)
    out = []
    counts = {tf: int(config.get('scanner', {}).get('candle_count', 250)) for tf in st.TF_MINUTES}
    for name, params, timeframes in strategies:
        rows = st.run_task(recent, name, params, timeframes, start, end - pd.Timedelta(days=31), config)
        decisions = la.sample_decisions(rows, samples)
        if not decisions:
            out.append({'strategy': name, 'symbol': symbol, 'checked': 0, 'lookahead_ok': None, 'recursive_ok': None, 'note': 'siqnal yoxdur'}); continue
        out.append(la.check_symbol(base, symbol, specs, name, params, timeframes, decisions, counts, scalp_params))
        print(f"  {name} {symbol}: {out[-1]['checked']} yoxlama, gələcək fərqi {out[-1]['lookahead_differences']}, "
              f"şam sayı fərqi {out[-1]['recursive_differences']}", flush=True)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--strategies', nargs='*'); parser.add_argument('--symbols', nargs='*')
    parser.add_argument('--samples', type=int, default=25, help='Signals checked per strategy x symbol')
    parser.add_argument('--months', type=int, default=6, help='Recent months to take the signals from')
    parser.add_argument('--workers', type=int, default=4); parser.add_argument('--spread-mult', type=float, default=1.25)
    args = parser.parse_args()
    settings = load_settings(require_credentials=False); config = settings.config
    history = research_history_dir(settings)
    manifest = json.loads((history / 'manifest.json').read_text(encoding='utf-8')) if (history / 'manifest.json').is_file() else {'symbols': []}
    symbols = [s for s in (args.symbols or [e['symbol'] for e in manifest.get('symbols', [])]) if (history / f'{s}_M1.parquet').is_file()]
    specs = json.loads((history / 'symbol_specs.json').read_text(encoding='utf-8')) if (history / 'symbol_specs.json').is_file() else {}
    entries = config.get('strategies', {})
    names = args.strategies or [n for n in REGISTRY if n in entries]
    scalp_params = entries.get('volatility_scalp', {}).get('params', {})
    jobs = []
    for symbol in symbols:
        group = st.group_of(symbol, specs)
        chosen = [(n, entries.get(n, {}).get('params', {}), list(entries.get(n, {}).get('timeframes', REGISTRY[n].required_timeframes)))
                  for n in names if group in entries.get(n, {}).get('groups', [group])]
        if chosen: jobs.append((str(history), symbol, specs, args.spread_mult, scalp_params, chosen, config, args.months, args.samples))
    print(f'Look-ahead check: {len(names)} strategies x {len(jobs)} symbols, {args.samples} signals each', flush=True)
    results = []
    with ProcessPoolExecutor(max_workers=max(1, args.workers)) as pool:
        for part in pool.map(_job, jobs): results.extend(part)
    out = settings.root / 'reports/strategy_test'; out.mkdir(parents=True, exist_ok=True)
    report = {'built_at_utc': datetime.now(timezone.utc).isoformat(), 'results': results,
              'all_lookahead_ok': all(r.get('lookahead_ok') is not False for r in results)}
    (out / 'lookahead.json').write_text(json.dumps(report, indent=2, default=str), encoding='utf-8')
    (out / 'lookahead.md').write_text(render(report), encoding='utf-8')
    print(render(report))
    return 0 if report['all_lookahead_ok'] else 2


def render(report: dict) -> str:
    lines = ['# Strategiya testinin dürüstlük yoxlaması', '',
             'Gələcək fərqi: qərar sonrakı şamlar əlavə olunanda dəyişirsə, strategiya gələcəyə baxır və onun test nəticəsi ETİBARSIZDIR.',
             'Şam sayı fərqi: 4 dəfə çox şamla qərar dəyişirsə, nəticə botun şam sayından asılıdır (10%-ə qədər normaldır).', '',
             '| Strategiya | Simvol | Yoxlama | Gələcək fərqi | Şam sayı fərqi | Nəticə |', '|---|---|---:|---:|---:|---|']
    for r in report['results']:
        if not r.get('checked'): lines.append(f"| {r['strategy']} | {r['symbol']} | 0 | – | – | {r.get('note', '')} |"); continue
        verdict = '❌ GƏLƏCƏYƏ BAXIR' if not r['lookahead_ok'] else ('⚠️ şam sayından asılıdır' if not r['recursive_ok'] else '✓ dürüst')
        lines.append(f"| {r['strategy']} | {r['symbol']} | {r['checked']} | {r['lookahead_differences']} | {r['recursive_share']:.0%} | {verdict} |")
    lines += ['', 'Ümumi: ' + ('hamısı gələcəyə baxmır ✓' if report['all_lookahead_ok'] else 'gələcəyə baxan strategiya VAR ❌ — onun nəticəsinə etibar etməyin')]
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    raise SystemExit(main())
