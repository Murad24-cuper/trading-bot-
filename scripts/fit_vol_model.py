"""HAR volatility model vs today's ATR stop sizing, per symbol, on the long history.

  1) Accuracy: the model is fitted on the years before --test-start and judged after it
     (error of the forecast 30-minute variance; ATR proxy fitted with the same freedom).
  2) Trading impact (if reports/strategy_test/trades.parquet exists): the strategy test's signals are
     re-exited with the bot's handling (B), once with today's ATR stop and once with a HAR stop of the
     SAME median size (only where the stop is wider/narrower changes). Test-period R is compared.

  python scripts/fit_vol_model.py --workers 4

Writes reports/volatility/summary.md / .json and data/vol_model.json (coefficients; the bot does not
use them until we decide to). Nothing in the bot changes.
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
import math
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd

from src.config import load_settings
from src.external_history import research_history_dir
from src.research import strategy_test as st
from src.research import volatility as vol


def _job(job):
    history, symbol, specs, spread_mult, test_start_ns, config, trades = job
    frames = st.read_frames(Path(history), symbol, spread_mult)
    m1 = frames['M1']; data = vol.build(m1)
    train = data['times'] < test_start_ns; test = ~train
    model = vol.fit(data, train)
    accuracy = vol.evaluate(model, data, test)
    impact = None
    if trades is not None and len(trades):
        risk = config['risk']; root = math.sqrt(max(1.0, float(risk['move_horizon_minutes'])))
        sl_mult = float(risk['sl_move_mult']); ratio = float(risk['tp_move_mult']) / sl_mult; hold = int(risk.get('max_hold_minutes', 30))
        slippage = float(config.get('backtest', {}).get('slippage_points', 1.0)); point = st.point_of(symbol, specs)
        arrays = {'open': m1['open'].to_numpy(), 'high': m1['high'].to_numpy(), 'low': m1['low'].to_numpy(), 'close': m1['close'].to_numpy(),
                  'spread': m1['spread'].to_numpy(), 'times': data['times']}
        atr = st.ind.atr(m1, 14).to_numpy(); sigma = vol.sigma_price(model, data)
        first = np.searchsorted(data['times'], trades['entry_ns'].to_numpy(), side='left')
        ok = (first > 0) & (first < len(m1))
        first = first[ok]; sub = trades[ok].reset_index(drop=True)
        atr_stop = atr[first - 1] * root * sl_mult; har_raw = sigma[first]
        good = np.isfinite(atr_stop) & np.isfinite(har_raw) & (atr_stop > 0) & (har_raw > 0)
        train_sig = good & (sub['entry_ns'].to_numpy() < test_start_ns)
        k = float(np.median(atr_stop[train_sig]) / np.median(har_raw[train_sig])) if train_sig.any() else float('nan')
        rows = []
        for i in np.flatnonzero(good):
            spread_price = max(0.0, float(arrays['spread'][first[i]])) * point
            res = {}
            for name, stop in (('atr', atr_stop[i]), ('har', har_raw[i] * k)):
                out = st.simulate(m1, arrays, int(first[i]), sub.at[i, 'direction'], float(stop), float(stop) * ratio + spread_price, hold, point, slippage)
                res[name] = None if out is None else out['net_r']; res[name + '_exit'] = 0 if out is None else out['exit_ns']
            rows.append({'strategy': sub.at[i, 'strategy'], 'symbol': symbol, 'entry_ns': int(sub.at[i, 'entry_ns']), 'period': sub.at[i, 'period'],
                         'atr_net_r': res['atr'], 'atr_exit_ns': res['atr_exit'], 'har_net_r': res['har'], 'har_exit_ns': res['har_exit']})
        frame = pd.DataFrame(rows)
        impact = []
        for strategy, part in frame.groupby('strategy'):
            entry = {'strategy': strategy}
            for name in ('atr', 'har'):
                kept = st.without_overlap(part, name)
                entry[name] = st.metrics(kept.loc[kept['period'] == 'imtahan', f'{name}_net_r'])
            impact.append(entry)
        impact = {'scale_k': k, 'by_strategy': impact}
    return symbol, model, accuracy, impact


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--symbols', nargs='*'); parser.add_argument('--test-start', default='2023-01-01')
    parser.add_argument('--spread-mult', type=float, default=1.25); parser.add_argument('--workers', type=int, default=2)
    args = parser.parse_args()
    settings = load_settings(require_credentials=False); config = settings.config
    history = research_history_dir(settings)
    manifest = json.loads((history / 'manifest.json').read_text(encoding='utf-8')) if (history / 'manifest.json').is_file() else {'symbols': []}
    symbols = [s for s in (args.symbols or [e['symbol'] for e in manifest.get('symbols', [])]) if (history / f'{s}_M1.parquet').is_file()]
    specs = json.loads((history / 'symbol_specs.json').read_text(encoding='utf-8')) if (history / 'symbol_specs.json').is_file() else {}
    trades_path = settings.root / 'reports/strategy_test/trades.parquet'
    trades = pd.read_parquet(trades_path, columns=['strategy', 'symbol', 'entry_ns', 'direction', 'period']) if trades_path.is_file() else None
    test_start = pd.Timestamp(args.test_start, tz='UTC').value
    jobs = [(str(history), s, specs, args.spread_mult, test_start, config, None if trades is None else trades[trades['symbol'] == s]) for s in symbols]
    results = {}
    with ProcessPoolExecutor(max_workers=max(1, args.workers)) as pool:
        for symbol, model, accuracy, impact in pool.map(_job, jobs):
            results[symbol] = {'model': model, 'accuracy': accuracy, 'impact': impact}
            print(f"  {symbol}: HAR {'daha yaxşı' if accuracy['har_better'] else 'daha yaxşı DEYİL'} ({(accuracy['improvement'] or 0):+.1%})", flush=True)
    (settings.root / 'data').mkdir(exist_ok=True)
    (settings.root / 'data' / 'vol_model.json').write_text(json.dumps({'built_at_utc': datetime.now(timezone.utc).isoformat(),
        'symbols': {s: r['model'] for s, r in results.items()}}, indent=2), encoding='utf-8')
    out = settings.root / 'reports/volatility'; out.mkdir(parents=True, exist_ok=True)
    report = {'built_at_utc': datetime.now(timezone.utc).isoformat(), 'test_start': args.test_start,
              'symbols': {s: {'accuracy': r['accuracy'], 'impact': r['impact']} for s, r in results.items()}}
    (out / 'summary.json').write_text(json.dumps(report, indent=2, default=str), encoding='utf-8')
    (out / 'summary.md').write_text(render(report), encoding='utf-8')
    print(render(report))
    return 0


def render(rep: dict) -> str:
    f = lambda v: '–' if v is None else f'{v:+.3f}'
    lines = ['# HAR volatillik modeli və indiki ATR', '', f"Model {rep['test_start']}-dən əvvəlki illərdə qurulub, sonrakı illərdə yoxlanılıb.", '',
             '## 1. Dəqiqlik (növbəti 30 dəqiqənin volatilliyi)', '', '| Simvol | HAR xəta | ATR xəta | Yaxşılaşma | HAR R² | ATR R² |', '|---|---:|---:|---:|---:|---:|']
    for s, r in rep['symbols'].items():
        a = r['accuracy']
        lines.append(f"| {s} | {a['har']['mse_log']:.3f} | {a['atr']['mse_log']:.3f} | {(a['improvement'] or 0):+.1%} | {a['har']['r2']:.2f} | {a['atr']['r2']:.2f} |")
    lines += ['', '## 2. Ticarətə təsiri (eyni orta stop ölçüsü, imtahan illəri)', '',
              '| Simvol | Strategiya | ATR stop: orta R (n) | HAR stop: orta R (n) | HAR 95% interval |', '|---|---|---:|---:|---|']
    any_impact = False
    for s, r in rep['symbols'].items():
        for e in (r['impact'] or {}).get('by_strategy', []):
            any_impact = True; h = e['har']
            ci = '–' if h.get('ci_low') is None else f"{h['ci_low']:+.3f}…{h['ci_high']:+.3f}"
            lines.append(f"| {s} | {e['strategy']} | {f(e['atr']['expectancy_r'])} ({e['atr']['trades']}) | {f(h['expectancy_r'])} ({h['trades']}) | {ci} |")
    if not any_impact: lines.append('| – | strategiya testi hələ işlədilməyib | | | |')
    lines += ['', 'Qərar: HAR həm dəqiqlikdə, həm də ticarət nəticəsində (interval ilə) ATR-dən yaxşıdırsa, botda HAR stopuna keçməyi təklif edəcəyəm.']
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    raise SystemExit(main())
