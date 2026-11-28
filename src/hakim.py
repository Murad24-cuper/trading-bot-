"""Hakim — a small decision layer that listens to several witnesses before an entry.

It is NOT a language model. Every witness returns a few numbers, all in R (1R = the trade's stop), and a weight
that grows with how much evidence stands behind it. Hakim then:

  1. takes the time machine's settings (5 stops × 5 targets × 4 time limits, played on similar past moments), keeps
     chooses inside the normal range (time_machine.normal_*) and outside it only by the exception rule,
     and judges each by its CAUTIOUS value — the average minus one standard error — instead of the raw average,
     because the best of 80 noisy averages is always flattered (winner's curse);
  2. throws out settings whose costs (spread + slippage, both sides) eat more than `max_cost_ratio` of the stop,
     settings whose holding time would run into a high-impact release, and — right after a release — the short
     stops that the extra volatility would hit;
  3. adds the small, shrunk opinions of the other witnesses: the chart setups firing now (how they did versus an
     average entry on this symbol), the few releases whose direction held up out of sample, and the live record
     of this strategy on this symbol;
  4. opens only when the result is at least `min_edge_r`.

Version 1 runs in SHADOW mode: it decides nothing, it writes what it would have done (data/hakim.jsonl) next to
what the time machine did, so both can be compared on real outcomes before Hakim gets any authority."""
from __future__ import annotations

import json
import math
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULTS = {'enabled': True, 'shadow': True, 'min_edge_r': 0.02, 'max_cost_ratio': 0.15, 'lcb_z': 1.0, 'analog_overlap': 4.0,
            'news_hot_ratio': 1.5, 'news_lookahead_min': 240, 'setup_weight': 0.5, 'news_dir_weight': 0.05, 'live_weight': 0.5,
            'live_prior_trades': 30, 'setup_prior_trades': 300}
_LOCK = threading.Lock()


def config_of(config: dict) -> dict:
    return {**DEFAULTS, **((config or {}).get('hakim') or {})}


def cell_sd(cell: dict) -> float:
    """Spread of one trade's result for a stop/target/time cell, from its hit rates (stop = −1R, target = +ratio R,
    time exits counted with a wide 0.6R spread around the mean)."""
    m = float(cell.get('expectancy_r') or 0.0); r = float(cell.get('ratio') or 1.0)
    pt, ps, pm = float(cell.get('target') or 0), float(cell.get('stop') or 0), float(cell.get('time') or 0)
    var = pt * (r - m) ** 2 + ps * (-1 - m) ** 2 + pm * (0.36 + m * m)
    return math.sqrt(max(var, 1e-6))


def cautious(cell: dict, z: float, overlap: float) -> float:
    """Average minus z standard errors. Similar moments overlap in time, so n counts as n / overlap."""
    n = max(1.0, float(cell.get('n') or 0) / max(1.0, overlap))
    return float(cell.get('expectancy_r') or 0.0) - z * cell_sd(cell) / math.sqrt(n)


class Hakim:
    def __init__(self, settings):
        self.settings = settings
        self.root = Path(settings.root)
        self.data = Path(getattr(settings, 'data_dir', self.root / 'data'))
        self._news = None; self._news_mtime = None
        self._setups = None; self._setups_mtime = None
        self._setup_cache: dict = {}

    # ---------------------------------------------------------------- witness files (made by the research scripts)
    def news_witness(self) -> dict:
        path = self.data / 'research' / 'news_witness.json'
        try:
            m = path.stat().st_mtime
            if m != self._news_mtime: self._news = json.loads(path.read_text(encoding='utf-8')); self._news_mtime = m
        except (OSError, ValueError): self._news = self._news or {}
        return self._news or {}

    def setup_table(self) -> dict:
        path = self.root / 'reports' / 'setup_machine' / 'summary.json'
        try:
            m = path.stat().st_mtime
            if m != self._setups_mtime:
                rows = json.loads(path.read_text(encoding='utf-8')).get('table', [])
                table = {}
                for row in rows:
                    b = row.get('base') or {}
                    if b.get('trades'): table[(row['symbol'], row['setup'])] = (float(b.get('expectancy_r') or 0), int(b['trades']))
                means = {}
                for (sym, _), (mean, n) in table.items(): means.setdefault(sym, []).append((mean, n))
                avg = {s: sum(m * n for m, n in v) / max(1, sum(n for _, n in v)) for s, v in means.items()}
                self._setups = {'table': table, 'avg': avg}; self._setups_mtime = m
        except (OSError, ValueError, KeyError): self._setups = self._setups or {'table': {}, 'avg': {}}
        return self._setups or {'table': {}, 'avg': {}}

    # ---------------------------------------------------------------- witnesses
    def news_state(self, symbol: str, logical: str, events: list, now: datetime) -> dict:
        """Next and last high-impact release for this symbol, and whether we are inside its hot window."""
        from .news import event_matches_symbol
        nxt = prev = None
        for e in events or []:
            if str(getattr(e, 'importance', '')).upper() != 'HIGH' or not event_matches_symbol(e, symbol): continue
            dt = (e.time - now).total_seconds() / 60
            if dt >= 0 and (nxt is None or dt < nxt[0]): nxt = (dt, e)
            if dt < 0 and (prev is None or dt > prev[0]): prev = (dt, e)
        w = (self.news_witness().get('symbols') or {})
        prof = None
        for name in (symbol, logical, logical + 'Cash'):
            if name in w: prof = w[name]; break
        hot_after = None
        if prev is not None and prof:
            minute = -prev[0]
            vals = [v for m, v in prof.get('profile', []) if v is not None and m <= minute < m + 5]
            hot_after = vals[0] if vals else None
        return {'next_min': (nxt[0] if nxt else None), 'next_event': (nxt[1].name if nxt else None),
                'since_min': (-prev[0] if prev else None), 'last_event': (prev[1] if prev else None),
                'hot_ratio': hot_after, 'window': (prof or {}).get('window')}

    def news_direction(self, symbol: str, logical: str, direction: str, last_event, since_min) -> tuple[float, str]:
        """Only the releases whose direction held up out of sample, only within an hour after them."""
        if last_event is None or since_min is None or since_min > 60: return 0.0, ''
        try:
            from .research.news_study import parse_value
            a, f = parse_value(getattr(last_event, 'actual', '')), parse_value(getattr(last_event, 'forecast', ''))
        except Exception: return 0.0, ''
        if not (math.isfinite(a) and math.isfinite(f)) or a == f: return 0.0, ''
        for row in self.news_witness().get('directional', []):
            if row.get('event') != last_event.name or row.get('symbol') not in (symbol, logical, logical + 'Cash'): continue
            # beta > 0: actual above forecast (good for the currency) moved this symbol up
            up = (a > f) == (float(row['beta']) > 0)
            agree = up == (direction == 'buy')
            return (1.0 if agree else -1.0), f"{last_event.name}: faktiki {'yuxarı' if a > f else 'aşağı'} → tarixdə {'qalxır' if up else 'düşür'} ({100 * row['hit_test']:.0f}% düz)"
        return 0.0, ''

    def setups_now(self, broker: str, logical: str, direction: str) -> list[dict]:
        """Chart setups firing on the last closed M15 bar, with how they did versus an average entry here."""
        try:
            from .research import setups as su
            from . import parquet_compat
        except Exception: return []
        hist = self.data / 'history'
        path = next((hist / f'{n}_M15.parquet' for n in (broker, logical) if (hist / f'{n}_M15.parquet').is_file()), None)
        if path is None: return []
        key = (str(path), path.stat().st_mtime)
        if self._setup_cache.get('key') != key:
            frame = parquet_compat.read_parquet(path)
            frame = frame.tail(3000)
            h1 = frame.resample('1h').agg({'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last'}).dropna()
            d1 = frame.resample('1D').agg({'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last'}).dropna()
            flags = su.detect(frame, h1, d1)
            last = flags.iloc[-1]
            self._setup_cache = {'key': key, 'fired': {name: int(v) for name, v in last.items() if v}}
        table = self.setup_table(); out = []
        for name, sign in self._setup_cache.get('fired', {}).items():
            for sym in (broker, logical, logical + 'Cash'):
                if (sym, name) in table['table']:
                    mean, n = table['table'][(sym, name)]
                    rel = mean - table['avg'].get(sym, mean)
                    same = (sign > 0) == (direction == 'buy')
                    out.append({'setup': name, 'same_side': same, 'relative_r': rel if same else -rel, 'trades': n}); break
        return out

    # ---------------------------------------------------------------- the decision
    def judge(self, *, symbol: str, logical: str, broker: str, direction: str, strategy: str, cells: list, spread: float,
              slippage: float, events: list, now: datetime, live: dict | None = None) -> dict:
        cfg = config_of(self.settings.config)
        witnesses, notes = [], []
        if not cells:
            return {'action': 'skip', 'reason': 'zaman maşınının variantları yoxdur', 'witnesses': witnesses}
        news = self.news_state(symbol, logical, events, now)
        hot = news['hot_ratio'] is not None and news['hot_ratio'] >= float(cfg['news_hot_ratio'])
        from .time_machine_live import config_of as tm_config
        from .research.time_machine import choose_cell
        tmc = tm_config(self.settings.config)
        allowed, dropped = [], {'cost': 0, 'news_ahead': 0, 'news_hot': 0}
        for c in cells:
            if c.get('expectancy_r') is None or not c.get('n'): continue
            stop = float(c.get('stop_distance') or 0)
            cost_ratio = (2 * max(0.0, slippage) + max(0.0, spread)) / stop if stop > 0 else 9
            if cost_ratio > float(cfg['max_cost_ratio']): dropped['cost'] += 1; continue
            if news['next_min'] is not None and news['next_min'] < float(c['minutes']): dropped['news_ahead'] += 1; continue
            if hot and float(c.get('scale') or 1) < 1.0: dropped['news_hot'] += 1; continue
            allowed.append({**c, 'cost_ratio': cost_ratio,
                            'cautious_r': cautious(c, float(cfg['lcb_z']), float(cfg['analog_overlap']))})
        raw_best = max((c for c in cells if c.get('expectancy_r') is not None), key=lambda c: c['expectancy_r'], default=None)
        witnesses.append({'name': 'Zaman maşını', 'r': (raw_best or {}).get('expectancy_r'),
                          'say': f"ən yaxşı orta {raw_best['expectancy_r']:+.3f}R ({raw_best['stop_name']} · {raw_best['ratio']}× · {raw_best['minutes']}d), {raw_best['n']} oxşar an" if raw_best else 'yoxdur'})
        witnesses.append({'name': 'Xərc', 'r': None, 'say': f"{dropped['cost']} variant xərc stopun {100 * float(cfg['max_cost_ratio']):.0f}%-dən çox olduğu üçün çıxdı"})
        news_say = []
        if news['next_min'] is not None: news_say.append(f"{news['next_event']} {news['next_min']:.0f} dəq sonra ({dropped['news_ahead']} variant onu keçirdi)")
        if news['since_min'] is not None: news_say.append(f"{news['last_event'].name} {news['since_min']:.0f} dəq əvvəl" + (f", bazar adi günün {news['hot_ratio']:.1f} qatı" if news['hot_ratio'] else ''))
        if not allowed:
            names = {'cost': 'xərc böyük', 'news_ahead': 'xəbərə toqquşur', 'news_hot': 'xəbərdən sonra stop qısa'}
            reason = 'heç bir variant qalmadı: ' + ', '.join(f'{names[k]} {v}' for k, v in dropped.items() if v)
            witnesses.append({'name': 'Xəbərlər', 'r': None, 'say': '; '.join(news_say) or 'yaxında vacib xəbər yoxdur'})
            return {'action': 'skip', 'reason': reason, 'witnesses': witnesses, 'dropped': dropped}
        best = choose_cell(allowed, tmc, score=lambda c: c['cautious_r'])     # cautious value inside the normal range
        if best is None:
            witnesses.append({'name': 'Xəbərlər', 'r': None, 'say': '; '.join(news_say) or 'yaxında vacib xəbər yoxdur'})
            return {'action': 'skip', 'reason': 'normal aralıqda variant qalmadı, istisna şərti də ödənmir', 'witnesses': witnesses, 'dropped': dropped}
        witnesses.append({'name': 'Aralıq', 'r': None, 'say': 'normal aralıqdan' if best['in_range'] else
                          f"istisna: aralıqdan kənar, hədəf ehtimalı {100 * float(best['target'] or 0):.0f}%"})
        edge = best['cautious_r']
        # small, shrunk opinions
        nd, nd_say = self.news_direction(symbol, logical, direction, news['last_event'], news['since_min'])
        news_r = nd * float(cfg['news_dir_weight'])
        witnesses.append({'name': 'Xəbərlər', 'r': news_r or None, 'say': '; '.join([*news_say, nd_say] if nd_say else news_say) or 'yaxında vacib xəbər yoxdur'})
        setups = self.setups_now(broker, logical, direction)
        k = float(cfg['setup_prior_trades'])
        setup_r = sum(s['relative_r'] * s['trades'] / (s['trades'] + k) for s in setups) * float(cfg['setup_weight'])
        setup_r = max(-0.15, min(0.15, setup_r))
        witnesses.append({'name': 'Qrafik', 'r': setup_r or None,
                          'say': ', '.join(f"{s['setup']} ({'eyni' if s['same_side'] else 'əks'} tərəf, {s['relative_r']:+.2f}R)" for s in setups) or 'son M15 şamında qurğu yoxdur'})
        live_r = 0.0
        if live and live.get('trades'):
            n = float(live['trades']); lr = float(live.get('live_r') or 0)
            live_r = max(-0.1, min(0.1, lr * n / (n + float(cfg['live_prior_trades'])) * float(cfg['live_weight'])))
        witnesses.append({'name': 'Canlı nəticə', 'r': live_r or None,
                          'say': f"{strategy} {symbol}: {live.get('trades')} ticarət, orta {float(live.get('live_r') or 0):+.2f}R" if live and live.get('trades') else 'canlı tarixçə azdır'})
        total = edge + news_r + setup_r + live_r
        cell = {k2: best[k2] for k2 in ('stop_name', 'ratio', 'minutes', 'scale', 'expectancy_r', 'cautious_r', 'cost_ratio', 'n', 'stop_distance', 'target_distance')}
        if total < float(cfg['min_edge_r']):
            return {'action': 'skip', 'edge_r': total, 'cell': cell, 'witnesses': witnesses, 'dropped': dropped,
                    'reason': f"ehtiyatlı hesab {total:+.3f}R < {float(cfg['min_edge_r']):+.2f}R"}
        return {'action': 'open', 'edge_r': total, 'cell': cell, 'witnesses': witnesses, 'dropped': dropped,
                'reason': f"{best['stop_name']} stop · {best['ratio']}× · {best['minutes']} dəq → ehtiyatlı {total:+.3f}R"}

    def log(self, row: dict) -> None:
        try:
            with _LOCK, (self.data / 'hakim.jsonl').open('a', encoding='utf-8') as fh:
                fh.write(json.dumps(row, ensure_ascii=False, default=lambda o: getattr(o, 'name', str(o))) + '\n')
        except OSError:
            pass
