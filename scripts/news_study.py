"""News on 18 years of history: which releases move our symbols, in which direction, for how long, and
whether trading the surprise pays after costs. Research only — nothing here changes the live bot.

Writes reports/news_study/summary.md, summary.json and reactions.parquet (one row per release × symbol, used
later by the decision layer).

Usage (server, one-off container):
  python scripts/news_study.py                    # downloads the archive once to data/news_archive/
  python scripts/news_study.py --calendar my.csv  # use a calendar file you already have
"""
from __future__ import annotations
import sys as _sys
for _stream in (_sys.stdout, _sys.stderr):
    try: _stream.reconfigure(encoding='utf-8', errors='replace')
    except Exception: pass
import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd

from src.config import load_settings
from src.external_history import research_history_dir
from src.news import symbol_currencies
from src.parquet_compat import write_parquet
from src.research import news_study as ns
from src.research import setup_machine as sm

ARCHIVE_URL = 'https://huggingface.co/datasets/Ehsanrs2/Forex_Factory_Calendar/resolve/main/forex_factory_cache.csv'
DEFAULT_SYMBOLS = ['GOLD', 'SILVER', 'US500Cash', 'US100Cash', 'US30Cash']


def download(url: str, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix('.part')
    req = urllib.request.Request(url, headers={'User-Agent': 'tradingbot-research/1.0'})
    with urllib.request.urlopen(req, timeout=120) as r, tmp.open('wb') as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk: break
            f.write(chunk)
    tmp.replace(target)
    return target


def fmt(v, d=2, sign=True):
    if v is None or (isinstance(v, float) and not np.isfinite(v)): return '–'
    return f'{v:+.{d}f}' if sign else f'{v:.{d}f}'


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--calendar', nargs='*', default=None, help='calendar CSV file(s); default: the archive (+ data/news_archive/*.csv)')
    ap.add_argument('--symbols', nargs='*', default=DEFAULT_SYMBOLS)
    ap.add_argument('--train-until', type=int, default=2018, help='learn directions on years up to this, judge on the years after')
    ap.add_argument('--out', default='reports/news_study')
    a = ap.parse_args()
    started = time.time()
    settings = load_settings()
    root = Path(settings.root); history = research_history_dir(settings)
    arch_dir = root / 'data' / 'news_archive'; archive = arch_dir / 'ff_2007_2025.csv'
    files = a.calendar
    if not files:
        if not archive.is_file():
            print(f'downloading calendar archive → {archive}')
            try: download(ARCHIVE_URL, archive)
            except Exception as e:
                print(f'download failed: {e}\nPut the CSV at {archive} (or pass --calendar) and run again.'); return 1
        files = [archive] + sorted(p for p in arch_dir.glob('*.csv') if p != archive)
    cal = ns.load_archive(files)
    print(f'calendar rows (high+medium): {len(cal)} · {cal["time"].min()} → {cal["time"].max()}')
    cal, imputed = ns.impute_times(cal)
    print('date-only rows:', imputed)
    cal, calib = ns.calibrate_times(cal); calib['imputed'] = imputed
    print('time check:', calib)
    cal = ns.add_surprise(cal)
    specs = json.loads((history / 'symbol_specs.json').read_text(encoding='utf-8')) if (history / 'symbol_specs.json').is_file() else {}

    all_rx, bases, coverage = [], {}, {}
    for sym in a.symbols:
        try: data = sm.load(history, sym, specs)
        except Exception as e: print(f'{sym}: history not loaded ({e})'); continue
        px = ns.prices_from(data)
        rx = ns.reactions(cal, px, symbol_currencies(sym))
        bases[sym] = ns.baseline_vol(px)
        coverage[sym] = {'history_from': str(data['m1'].index[0]), 'history_to': str(data['m1'].index[-1]), 'releases': int(len(rx))}
        print(f'{sym}: {len(rx)} releases with prices · baseline 5-min vol {bases[sym]:.3f}')
        if len(rx): all_rx.append(rx)
    if not all_rx: print('no reactions computed'); return 1
    rx = pd.concat(all_rx, ignore_index=True)

    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    write_parquet(rx.drop(columns=['vol', 'vol_abn']), out / 'reactions.parquet')
    high = rx[rx['impact'] == 'high']

    # 1. ranking: which releases move each symbol most (15 minutes)
    rank = (rx.assign(abs15=rx['r15'].abs(), abs60=rx['r60'].abs())
            .groupby(['symbol', 'event', 'impact']).agg(n=('abs15', 'size'), move15=('abs15', 'median'), move60=('abs60', 'median'),
                                                         abn15=('abn15', 'median'), mfe=('mfe60', 'median'), mae=('mae60', 'median')).reset_index())
    rank = rank[rank['n'] >= 30].sort_values(['symbol', 'abn15'], ascending=[True, False])
    key_events = ['Non-Farm Employment Change', 'CPI m/m', 'Core CPI m/m', 'FOMC Statement', 'Federal Funds Rate']
    check = rank[rank['event'].isin(key_events)][['symbol', 'event', 'n', 'abn15', 'move15']]
    print('sanity (largest releases should be well above 1.0× ordinary):'); print(check.to_string(index=False))
    # 2. direction vs surprise
    dirs = {h: ns.directional(rx, h, a.train_until) for h in (5, 15, 60)}
    # 3. trade the surprise (enter +1 or +2 minutes, exit +15/+60)
    trades = {f'{e}->{h}': ns.trade_test(rx, e, h, a.train_until) for e in (1, 5) for h in (15, 60)}
    # 4. blackout window per symbol
    profiles = {s: ns.blackout_profile(high[high['symbol'] == s]) for s in high['symbol'].unique()}
    windows = {s: ns.suggested_window(p) for s, p in profiles.items()}

    # ---------------- report
    L = ['# Xəbərlər tarixdə — nə təsir edir, hansı istiqamətdə, nə qədər', '',
         f'Təqvim: {len(cal)} vacib/orta xəbər, {cal["time"].min():%Y-%m} → {cal["time"].max():%Y-%m}. '
         f'Vaxt yoxlaması: {calib}. Öyrənmə ≤{a.train_until}, yoxlama {a.train_until + 1}+.',
         '', 'Ölçü vahidi "scale": həmin alətin son 3 gündəki tipik 15 dəqiqəlik hərəkəti. 1.0 = adi 15 dəqiqə.', '']
    L += ['## Yoxlama: ən böyük xəbərlər', '', '| Alət | Xəbər | Say | × adi gün | 15 dəq (scale) |', '|---|---|---|---|---|']
    L += [f'| {r.symbol} | {r.event} | {r.n} | {fmt(r.abn15, 1, False)} | {fmt(r.move15, 2, False)} |' for r in check.itertuples()]
    L += ['']
    L += ['## Qadağan pəncərəsi (yüksək təsirli xəbərlər)', '', 'Müqayisə: həmin dəqiqələr, xəbərsiz son 10 gündə (birjanın açılışı və gecə sakitliyi beləcə çıxılır).', '',
          '| Alət | Xəbərdən əvvəl | Sonra | 0-5 dəq (× adi gün) | 30-35 dəq | 60-65 dəq |', '|---|---|---|---|---|---|']
    for s, p in profiles.items():
        if p.empty: continue
        g = lambda m: p.loc[p['minute'] == m, 'median'].iloc[0] if (p['minute'] == m).any() else np.nan
        b, af = windows[s]
        L.append(f'| {s} | {b} dəq | {af} dəq | {fmt(g(0), 1, False)} | {fmt(g(30), 1, False)} | {fmt(g(60), 1, False)} |')
    L += ['', '(Pəncərə: medianı adinin 1.5 qatından yuxarı qalan dəqiqələr. Bot indi 15/15 istifadə edir.)', '']
    L += ['## Ən çox hərəkət etdirən xəbərlər', '', '"× adi gün": 15 dəqiqəlik hərəkət, xəbərsiz günlərdə eyni saatdakının neçə qatı.', '']
    for s, g in rank.groupby('symbol'):
        L += [f'### {s}', '', '| Xəbər | Təsir | Say | × adi gün | 15 dəq (scale) | 60 dəq | 1 saatda ən yuxarı | ən aşağı |', '|---|---|---|---|---|---|---|---|']
        for r in g.head(14).itertuples():
            L.append(f'| {r.event} | {r.impact} | {r.n} | {fmt(r.abn15, 1, False)} | {fmt(r.move15, 2, False)} | {fmt(r.move60, 2, False)} | {fmt(r.mfe)} | {fmt(r.mae)} |')
        L.append('')
    L += ['## Qiymət sürprizin ardınca gedirmi? (yoxlama illəri, 15 dəq)', '',
          '| Alət | Xəbər | Öyrənmə | Yoxlama | beta | korrelyasiya (öyrənmə → yoxlama) | böyük sürprizdə istiqamət düzlüyü |', '|---|---|---|---|---|---|---|']
    d15 = dirs[15]
    if not d15.empty:
        for r in d15.sort_values('corr_test', key=lambda s: -s.abs()).head(25).itertuples():
            L.append(f'| {r.symbol} | {r.event} | {r.n_train} | {r.n_test} | {fmt(r.beta)} | {fmt(r.corr_train)} → {fmt(r.corr_test)} | {fmt(r.hit_test * 100 if np.isfinite(r.hit_test) else np.nan, 0, False)}% ({r.big_surprises_test}) |')
    L += ['', '## Sürprizdə ticarət — xərclər çıxılandan sonra (yoxlama illəri)', '',
          'Qayda: xəbərdən 1 (və ya 5) dəqiqə sonra, öyrənmə illərinin istiqamətində gir, 15 (və ya 60) dəqiqədə çıx; yalnız |sürpriz| ≥ 1σ.', '']
    for key, t in trades.items():
        if t.empty: continue
        good = t[(t['t'] >= 2) & (t['trades'] >= 15)].sort_values('mean_net', ascending=False)
        L += [f'### giriş +{key.split("->")[0]} dəq → çıxış +{key.split("->")[1]} dəq: {len(t)} cüt yoxlandı, {len(good)} cüt t≥2', '']
        if len(good):
            L += ['| Alət | Xəbər | Ticarət | Orta netto (scale) | t | Uduş | Xərc |', '|---|---|---|---|---|---|---|']
            for r in good.head(15).itertuples():
                L.append(f'| {r.symbol} | {r.event} | {r.trades} | {fmt(r.mean_net)} | {fmt(r.t, 1)} | {fmt(r.win * 100, 0, False)}% | {fmt(r.mean_cost, 2, False)} |')
        L.append(f'Bütün cütlərin ortası: {fmt(t["mean_net"].mean())} scale · müsbət olanlar {int((t["mean_net"] > 0).sum())}/{len(t)}')
        L.append('')
    n_tests = sum(len(t) for t in trades.values())
    L += [f'Qeyd: {n_tests} cüt yoxlanıb; təsadüfən t≥2 çıxan təxminən {max(1, int(n_tests * 0.023))} cüt gözlənilir. Az ticarətli nəticələrə ehtiyatla baxın.',
          f'Vaxt: {time.time() - started:.0f} san.']
    (out / 'summary.md').write_text('\n'.join(L) + '\n', encoding='utf-8')
    summary = {'calendar': {'rows': int(len(cal)), 'from': str(cal['time'].min()), 'to': str(cal['time'].max()), 'time_check': calib},
               'coverage': coverage, 'train_until': a.train_until,
               'windows': {s: {'before': w[0], 'after': w[1]} for s, w in windows.items()},
               'profiles': {s: p.to_dict('records') for s, p in profiles.items()},
               'ranking': rank.to_dict('records'), 'direction': {str(h): d.to_dict('records') for h, d in dirs.items()},
               'trades': {k: t.to_dict('records') for k, t in trades.items()}}
    (out / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, default=str, indent=1), encoding='utf-8')
    # what the decision layer (Hakim) reads: hot windows, per-event strength, and the few directions that held up
    consistent = []
    if not d15.empty:
        c = d15[(np.sign(d15['corr_train']) == np.sign(d15['corr_test'])) & (d15['corr_test'].abs() >= 0.2)
                & (d15['big_surprises_test'] >= 10) & (d15['hit_test'] >= 0.65)]
        consistent = c[['symbol', 'event', 'beta', 'corr_train', 'corr_test', 'hit_test', 'big_surprises_test', 'n_train', 'n_test']].to_dict('records')
    witness = {'made_at': pd.Timestamp.now(tz='UTC').isoformat(), 'train_until': a.train_until,
               'symbols': {s: {'window': {'before': windows[s][0], 'after': windows[s][1]},
                               'profile': [[int(m), (float(v) if np.isfinite(v) else None)] for m, v in zip(p['minute'], p['median'])]}
                           for s, p in profiles.items() if not p.empty},
               'events': {f'{r.symbol}|{r.event}': {'impact': r.impact, 'n': int(r.n), 'abn15': (float(r.abn15) if np.isfinite(r.abn15) else None),
                                                   'move60': float(r.move60)} for r in rank.itertuples()},
               'directional': consistent}
    wdir = root / 'data' / 'research'; wdir.mkdir(parents=True, exist_ok=True)
    (wdir / 'news_witness.json').write_text(json.dumps(witness, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'written {out}/summary.md · summary.json · reactions.parquet ({len(rx)} rows) in {time.time() - started:.0f}s')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
