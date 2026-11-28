"""Chart-reading time machine on the long history: all classic setups, walk-forward, real costs.

Writes reports/setup_machine/summary.md, summary.json and trades.parquet. Research only: nothing
here changes the live bot.

Usage:
  python scripts/setup_machine.py                       # GOLD, US500Cash, US100Cash
  python scripts/setup_machine.py --costs data/execution_costs.json --symbols GOLD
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
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd

from src.config import load_settings
from src.external_history import research_history_dir
from src.parquet_compat import write_parquet
from src.research import setup_machine as sm
from src.research import setups as su

DEFAULT_SYMBOLS = ['GOLD', 'US500Cash', 'US100Cash']


def _fmt(v, digits=3, sign=True):
    if v is None or (isinstance(v, float) and not np.isfinite(v)): return '–'
    return f'{v:+.{digits}f}' if sign else f'{v:.{digits}f}'


def _pct(v):
    return '–' if v is None else f'{100 * v:.0f}%'


def report(all_trades: pd.DataFrame, costs: dict, args) -> tuple[str, dict]:
    taken = all_trades[all_trades['taken_kept']]; base = all_trades[all_trades['base_kept']]
    total_t, total_b = sm.stats(taken['r']), sm.stats(base['r'])
    lines = ['# Qrafik oxuyan zaman maşını — uzun tarix testi', '',
             f'Hesablandı: {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC. {len(su.SETUPS)} məşhur setup, {len(sm.EXITS)} çıxış ayarı. '
             f'Hər il YALNIZ əvvəlki {args.train_years} ilə görə: setupun çıxışı seçilir, sonra hər yeni siqnal üçün keçmişdə ən oxşar '
             f'{args.k} qrafik tapılır; onların xərcdən sonrakı orta nəticəsi +{args.min_edge}R-dən yüksəkdirsə ticarət edilir.',
             'Spred: son 365 günün saatlıq medianı (indiki broker xərci) bütün illərə tətbiq olunub.', '',
             '## Ümumi nəticə (nümunədən kənar, bütün illər)', '',
             '| | Ticarət | Orta R | 95% interval | Şans ehtimalı | PF | Cəmi R |', '|---|---:|---:|---|---:|---:|---:|']
    for label, s in (('Zaman maşını seçib', total_t), ('Hamısı (seçimsiz)', total_b)):
        lines.append(f"| {label} | {s['trades']} | {_fmt(s['expectancy_r'])} | {_fmt(s['ci_low'])}…{_fmt(s['ci_high'])} | {_pct(s['p_not_positive'])} | {_fmt(s['profit_factor'], 2, False)} | {_fmt(s['total_r'], 1)} |")
    lines += ['', 'Şans ehtimalı: həqiqi orta nəticənin ≤0 olma ehtimalı. 5%-dən aşağı = etibarlı, 20%-dən yuxarı = çox güman ki şans.', '',
              '## İllər üzrə (zaman maşını seçib)', '', '| İl | Ticarət | Orta R | Cəmi R | Hamısı: orta R |', '|---|---:|---:|---:|---:|']
    for year in sorted(all_trades['year'].unique()):
        t = sm.stats(taken.loc[taken['year'] == year, 'r']); b = sm.stats(base.loc[base['year'] == year, 'r'])
        lines.append(f"| {year} | {t['trades']} | {_fmt(t['expectancy_r'])} | {_fmt(t['total_r'], 1)} | {_fmt(b['expectancy_r'])} |")
    lines += ['', '## Simvol × setup', '',
              '| Simvol | Setup | Növ | Seçilən: ticarət | Orta R | 95% interval | Şans ehtimalı | Hamısı: ticarət | Orta R |',
              '|---|---|---|---:|---:|---|---:|---:|---:|']
    table = []
    for (symbol, setup), g in all_trades.groupby(['symbol', 'setup']):
        t = sm.stats(g.loc[g['taken_kept'], 'r']); b = sm.stats(g.loc[g['base_kept'], 'r'])
        table.append({'symbol': symbol, 'setup': setup, 'family': su.SETUPS[setup][0], 'taken': t, 'base': b})
    table.sort(key=lambda x: (x['taken']['expectancy_r'] if x['taken']['trades'] >= 30 else -9), reverse=True)
    for row in table:
        t, b = row['taken'], row['base']
        lines.append(f"| {row['symbol']} | {row['setup']} | {row['family']} | {t['trades']} | {_fmt(t['expectancy_r'])} | "
                     f"{_fmt(t['ci_low'])}…{_fmt(t['ci_high'])} | {_pct(t['p_not_positive'])} | {b['trades']} | {_fmt(b['expectancy_r'])} |")
    lines += ['', '## Xərclər', '', '| Simvol | Point (fayl / istifadə) | Median spred | Spred, 1 ATR stopun %-i |', '|---|---|---:|---:|']
    for symbol, c in costs.items():
        lines.append(f"| {symbol} | {c['spec_point']} / {c['point']} | {c['spread_median']:.5g} | {100 * c['spread_vs_stop']:.1f}% |")
    lines += ['', '## Setuplar', '']
    lines += [f'- **{name}** ({fam}): {text}' for name, (fam, text) in su.SETUPS.items()]
    summary = {'built_at_utc': datetime.now(timezone.utc).isoformat(), 'taken': total_t, 'baseline': total_b,
               'params': {'k': args.k, 'min_edge': args.min_edge, 'train_years': args.train_years},
               'exits': sm.EXITS, 'costs': costs, 'table': table}
    return '\n'.join(lines) + '\n', summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--symbols', nargs='*', default=DEFAULT_SYMBOLS)
    parser.add_argument('--costs', default=None, help='data/execution_costs.json (spread multiplier and slippage per symbol)')
    parser.add_argument('--k', type=int, default=100, help='Similar past charts per decision')
    parser.add_argument('--min-edge', type=float, default=0.05, help='Trade only when similar charts averaged above this R')
    parser.add_argument('--train-years', type=int, default=6)
    parser.add_argument('--out', default='reports/setup_machine')
    args = parser.parse_args()
    settings = load_settings(require_credentials=False)
    history = research_history_dir(settings)
    specs = json.loads((history / 'symbol_specs.json').read_text(encoding='utf-8')) if (history / 'symbol_specs.json').is_file() else {}
    cost_file = {}
    if args.costs:
        try: cost_file = json.loads(Path(args.costs).read_text(encoding='utf-8')).get('symbols', {})
        except (OSError, ValueError) as error: print(f'--costs could not be read: {error}'); return 1
    aliases = (settings.config.get('universe') or {}).get('symbol_aliases') or {}
    def cost_of(symbol):
        names = [symbol] + [n for k, v in aliases.items() if symbol == k or symbol in (v or []) for n in [k, *(v or [])]]
        return next((cost_file[n] for n in names if n in cost_file), {})
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    frames, costs = [], {}
    started = time.time()
    for symbol in args.symbols:
        if not (history / f'{symbol}_M1.parquet').is_file():
            print(f'{symbol}: tarixçə yoxdur, keçirəm', flush=True); continue
        cost = cost_of(symbol)
        data = sm.load(history, symbol, specs, float(cost.get('spread_mult', 1.0)))
        slip = float(cost.get('slippage_points', 0.0)) * data['point']
        ev = sm.events(data)
        print(f'{symbol}: {len(ev):,} setup siqnalı; point {data["point"]} (fayl: {data["spec_point"]}); hesablanır...', flush=True)
        if ev.empty: continue
        r = sm.outcomes(data, ev, slip)
        wf = sm.walk_forward(ev, r, k=args.k, min_edge=args.min_edge, train_years=args.train_years)
        if wf.empty: continue
        wf.insert(0, 'symbol', symbol); frames.append(wf)
        costs[symbol] = {'point': data['point'], 'spec_point': data['spec_point'], 'spread_median': data['spread_median'],
                         'spread_vs_stop': float(np.median(data['spread_median'] / ev['atr15'])), 'slippage_price': slip}
        s = sm.stats(wf.loc[wf['taken_kept'], 'r'])
        print(f'  {symbol}: seçilən {s["trades"]} ticarət, orta {_fmt(s["expectancy_r"])}R ({time.time() - started:.0f} san)', flush=True)
    if not frames:
        print('Nəticə yoxdur.'); return 1
    trades = pd.concat(frames, ignore_index=True)
    write_parquet(trades, out / 'trades.parquet')
    text, summary = report(trades, costs, args)
    (out / 'summary.md').write_text(text, encoding='utf-8')
    (out / 'summary.json').write_text(json.dumps(summary, indent=1, default=float), encoding='utf-8')
    t = summary['taken']
    print(f"Bitdi: seçilən {t['trades']} ticarət, orta {_fmt(t['expectancy_r'])}R, şans ehtimalı {_pct(t['p_not_positive'])}.")
    print(f'Hesabat: {out / "summary.md"}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
