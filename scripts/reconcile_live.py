"""Live versus test report (run where the bot's database is, i.e. on the server).

Compares the bot's real fills, spreads and results with the strategy test's assumptions and
results, and writes data/execution_costs.json for `run_strategy_test.py --costs` (costs are only
ever raised from the defaults, never lowered).

  python scripts/reconcile_live.py
  python scripts/reconcile_live.py --days 60

Writes reports/live_vs_test.md / .json and data/execution_costs.json. Read-only towards the bot.
"""
from __future__ import annotations
import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):  # Windows konsolu (cp1252) Azərbaycan hərflərində çökməsin
    try:
        _stream.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
from datetime import datetime, timedelta, timezone
from pathlib import Path
import argparse
import json
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd

from src.config import load_settings
from src.external_history import research_history_dir
from src import parquet_compat
from src.research import reconcile as rc


def _rows(db: Path, sql: str, params=()) -> list[dict]:
    with sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True) as connection:
        connection.row_factory = sqlite3.Row
        return [dict(r) for r in connection.execute(sql, params)]


def history_spread(history: Path, names: list[str], point: float, years: int = 2) -> pd.Series | None:
    for name in names:
        path = history / f'{name}_M1.parquet'
        if not path.is_file() or 'spread' not in parquet_compat.read_parquet_columns(path): continue
        frame = parquet_compat.read_parquet(path, columns=['spread'])
        index = pd.DatetimeIndex(frame.index); index = index.tz_localize('UTC') if index.tz is None else index.tz_convert('UTC')
        frame.index = index; frame = frame[frame.index >= frame.index.max() - pd.Timedelta(days=365 * years)]
        return (frame['spread'].astype(float) * point).groupby(frame.index.hour).median()
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--days', type=int, default=90); parser.add_argument('--spread-mult', type=float, default=1.25)
    args = parser.parse_args()
    settings = load_settings(require_credentials=False); config = settings.config
    db = Path(settings.db_path); data_dir = Path(settings.data_dir)
    since = (datetime.now(timezone.utc) - timedelta(days=args.days)).isoformat()
    trades = _rows(db, "SELECT ticket,symbol,direction,strategy,open_time,close_time,status,profit,commission,swap,features FROM trades WHERE open_time>=?", (since,))
    closed = [t for t in trades if t['status'] == 'closed']
    assumed = float((config.get('backtest') or {}).get('slippage_points', 1.0))
    execution = rc.execution(closed, assumed)
    live_spread = pd.DataFrame(_rows(db, "SELECT symbol,hour_utc,spread_price FROM spread_samples WHERE time>=?", (since,)))
    history = research_history_dir(settings)
    specs = json.loads((history / 'symbol_specs.json').read_text(encoding='utf-8')) if (history / 'symbol_specs.json').is_file() else {}
    aliases = (config.get('universe') or {}).get('symbol_aliases') or {}
    hist = {}
    for symbol in (live_spread['symbol'].unique() if not live_spread.empty else []):
        logical = next((k for k, v in aliases.items() if symbol == k or symbol in (v or [])), symbol)
        names = list(dict.fromkeys([symbol, logical]))
        point = next((float((specs.get(n) or {}).get('point') or 0) for n in names if (specs.get(n) or {}).get('point')), 0.0)
        if point > 0:
            series = history_spread(history, names, point)
            if series is not None: hist[symbol] = series
    spread = rc.spread_ratio(live_spread, hist, args.spread_mult) if not live_spread.empty else {}
    summary = {}
    try: summary = json.loads((data_dir / 'strategy_test.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): pass
    expected = {(r['strategy'], r['symbol']): (r.get('imtahan') or {}).get('expectancy_r') for r in summary.get('overall', [])
                if r.get('variant') == 'b' and not r.get('mtf_filter')}
    # The test names symbols as in the history; live trades use broker names: map both ways.
    for (strategy, symbol), value in list(expected.items()):
        for logical, names in aliases.items():
            if symbol == logical or symbol in (names or []):
                for n in [logical, *(names or [])]: expected.setdefault((strategy, n), value)
    results = rc.results(closed, expected)
    predictions = []
    try:
        for line in (data_dir / 'simulations.jsonl').read_text(encoding='utf-8').splitlines():
            try: predictions.append(json.loads(line))
            except ValueError: continue
    except OSError: pass
    tm = rc.time_machine(predictions, trades)
    costs = rc.costs_file(execution, spread, assumed, args.spread_mult)
    (data_dir / 'execution_costs.json').write_text(json.dumps({'built_at_utc': datetime.now(timezone.utc).isoformat(), 'symbols': costs}, indent=2), encoding='utf-8')
    report = {'built_at_utc': datetime.now(timezone.utc).isoformat(), 'days': args.days, 'closed_trades': len(closed),
              'execution': execution, 'spread': spread, 'results': results, 'time_machine': tm, 'costs': costs,
              'test_available': bool(summary)}
    out = settings.root / 'reports'; out.mkdir(parents=True, exist_ok=True)
    (out / 'live_vs_test.json').write_text(json.dumps(report, indent=2, default=str), encoding='utf-8')
    (out / 'live_vs_test.md').write_text(render(report), encoding='utf-8')
    print(render(report))
    return 0


def render(rep: dict) -> str:
    f = lambda v, d=3: '–' if v is None else f'{v:+.{d}f}'
    lines = ['# Canlı və test: uyğunluq hesabatı', '', f"Son {rep['days']} gün, {rep['closed_trades']} bağlanmış əməliyyat.", '',
             '## 1. İcra: real slippage', '', '| Simvol | Əməliyyat | Median (point) | Orta | 90% | Testin fərziyyəsi |', '|---|---:|---:|---:|---:|---:|']
    for s, e in rep['execution'].items():
        lines.append(f"| {s} | {e['trades']} | {e['median_points']:.1f} | {e['mean_points']:.1f} | {e['p90_points']:.1f} | {e['assumed_points']:.1f}{' ⚠️' if e['worse_than_assumed'] else ''} |")
    if not rep['execution']: lines.append('| – | hələ icra məlumatı yoxdur (yeni əməliyyatlarla yığılır) | | | | |')
    lines += ['', '## 2. Spred: canlı / tarixçə', '', '| Simvol | Saat | Nümunə | Median nisbət | Ən pis saat | Testdə | Tövsiyə |', '|---|---:|---:|---:|---:|---:|---:|']
    for s, e in rep['spread'].items():
        lines.append(f"| {s} | {e['hours']} | {e['samples']} | {e['median_ratio']:.2f}× | {e['worst_hour_ratio']:.2f}× | {e['test_mult']:.2f}× | {e['suggested_mult']:.2f}×{' ⚠️' if e['suggested_mult'] > e['test_mult'] else ''} |")
    lines += ['', '## 3. Nəticə: canlı R və test R', '']
    if not rep['test_available']: lines += ['Strategiya testinin nəticəsi serverdə yoxdur (data/strategy_test.json).', '']
    lines += ['| Strategiya | Simvol | Canlı ticarət | Canlı orta R | 95% interval | Test orta R | Nəticə |', '|---|---|---:|---:|---|---:|---|']
    for r in rep['results']:
        ci = '–' if r['ci_low'] is None else f"{r['ci_low']:+.2f}…{r['ci_high']:+.2f}"
        lines.append(f"| {r['strategy']} | {r['symbol']} | {r['trades']} | {f(r['live_r'])} | {ci} | {f(r['test_r'])} | {r['verdict']} |")
    tm = rep['time_machine']
    lines += ['', '## 4. Zaman maşını: proqnoz və real', '']
    if not tm.get('enough'): lines.append(f"Hələ az məlumat ({tm.get('pairs', 0)} cüt, ən azı 10 lazımdır).")
    else:
        lines.append(f"{tm['pairs']} əməliyyat. Orta proqnoz {f(tm['mean_predicted'])}R, orta real {f(tm['mean_real'])}R, korrelyasiya {f(tm['correlation'], 2)}.")
        lines += ['', '| Proqnoz qrupu | n | Proqnoz R | Real R |', '|---|---:|---:|---:|']
        for i, b in enumerate(tm['by_third'], 1): lines.append(f"| {i} (aşağıdan yuxarı) | {b['n']} | {f(b['predicted'])} | {f(b['real'])} |")
    lines += ['', '## 5. Strategiya testi üçün real xərclər (data/execution_costs.json)', '',
              'Testin fərziyyəsindən yalnız PİS olan yerdə dəyişir (heç vaxt ucuzlaşdırmır).', '', '| Simvol | Slippage (point) | Spred çarpanı |', '|---|---:|---:|']
    for s, c in rep['costs'].items(): lines.append(f"| {s} | {c['slippage_points']} | {c['spread_mult']}× |")
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    raise SystemExit(main())
