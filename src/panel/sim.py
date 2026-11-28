"""Panel helpers: time-machine simulation from the live market file, the simulation log, today's
trades and the pre-order risk card. Read-only towards the bot (it only reads market.json and the DB)."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import math
import threading

from ..external_history import research_history_dir
from ..research import time_machine as tm
from ..strategy_guard import trade_r

_LOCK = threading.Lock()
_INDEX: dict[str, tuple[float, dict]] = {}
SCALES = {'Qısa': 0.5, 'Normal': 1.0, 'Geniş': 1.5}
LOG_NAME = 'simulations.jsonl'
MIN_LOT_PANEL_CAP_PCT = 2.0


def market_symbol(data_dir: Path, symbol: str) -> dict | None:
    try: data = json.loads((Path(data_dir) / 'market.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): return None
    return next((s for s in data.get('symbols', []) if s.get('symbol') == symbol or s.get('broker') == symbol), None)


def _index(settings, data_dir: Path, symbol: str) -> dict:
    history = research_history_dir(settings)
    cache = Path(data_dir) / 'time_machine' / f'{symbol}.npz'
    stamp = cache.stat().st_mtime if cache.is_file() else 0.0
    with _LOCK:
        cached = _INDEX.get(symbol)
        if cached and cached[0] == stamp: return cached[1]
        index = tm.load_index(history, symbol, Path(data_dir) / 'time_machine', build=False)   # never build here: the panel has 512 MB
        if len(_INDEX) >= 2: _INDEX.pop(next(iter(_INDEX)))         # keep memory small: two symbols at most
        _INDEX[symbol] = (stamp, index)
        return index


def _point(settings, symbol: str) -> float:
    try:
        specs = json.loads((research_history_dir(settings) / 'symbol_specs.json').read_text(encoding='utf-8'))
        return float((specs.get(symbol) or {}).get('point') or 0)
    except (OSError, ValueError, TypeError): return 0.0


def levels(m: dict, direction: str, sl: float = 0.0, tp: float = 0.0, scale: str = 'Normal') -> tuple[float, float, float]:
    """Entry price and stop/target distances: the user's own prices, else the bot's automatic ones times the scale."""
    price = float(m['ask'] if direction == 'buy' else m['bid']); sign = 1.0 if direction == 'buy' else -1.0
    if sl and tp:
        stop, target = (price - float(sl)) * sign, (float(tp) - price) * sign
        if stop <= 0: raise ValueError('Stop alışda qiymətdən aşağı, satışda yuxarı olmalıdır')
        if target <= 0: raise ValueError('Hədəf alışda qiymətdən yuxarı, satışda aşağı olmalıdır')
        return price, stop, target
    auto = (m.get('auto') or {}).get(direction)
    if not auto: raise ValueError('Avtomatik stop hesablanmayıb (bazar məlumatı azdır)')
    k = SCALES.get(scale, 1.0)
    return price, float(auto['stop_distance']) * k, abs(float(auto['tp']) - float(auto['entry'])) * k


def simulate(settings, data_dir: Path, body: dict, now: datetime | None = None) -> dict:
    symbol = str(body.get('symbol') or ''); direction = str(body.get('direction') or '')
    if direction not in ('buy', 'sell'): raise ValueError('İstiqamət buy və ya sell olmalıdır')
    minutes = int(body.get('minutes') or 30)
    if minutes not in (15, 30, 60): raise ValueError('Vaxt 15, 30 və ya 60 dəqiqə ola bilər')
    m = market_symbol(data_dir, symbol)
    if m is None: raise ValueError(f'{symbol}: canlı bazar məlumatı yoxdur')
    # The long history may be named after the broker symbol (US500Cash) or the logical one (US500).
    names = [n for n in dict.fromkeys([m.get('broker'), m.get('symbol'), symbol]) if n]
    logical = next((n for n in names if (Path(data_dir) / 'time_machine' / f'{n}.npz').is_file()), m.get('symbol') or symbol)
    price, stop, target = levels(m, direction, float(body.get('sl') or 0), float(body.get('tp') or 0), str(body.get('scale') or 'Normal'))
    state = tm.live_state((m.get('candles') or {}).get('M1') or [], (m.get('candles') or {}).get('M15') or [])
    try: index = _index(settings, data_dir, logical)
    except LookupError as error: raise ValueError(str(error))
    now = now or datetime.now(timezone.utc)
    slippage = float(settings.config.get('backtest', {}).get('slippage_points', 1.0)) * _point(settings, logical)
    out = tm.simulate(index, hour=now.hour, trend=state['trend'], direction=direction, price=price, atr=state['atr'],
                      stop_distance=stop, target_distance=target, spread=float(m.get('spread') or 0), minutes=minutes,
                      slippage_price=slippage)
    calibration = tm.read_calibration(Path(data_dir) / 'time_machine' / 'calibration.json').get('symbols', {}).get(logical)
    out['reliability'] = 'yoxlanmayıb' if not calibration or not calibration.get('samples') else ('etibarlı' if calibration.get('reliable') else 'etibarlı deyil')
    shown = m.get('symbol') or symbol                     # the name the screen uses; the index may be stored under the broker name
    out.update({'symbol': shown, 'history_symbol': logical, 'broker': m.get('broker'), 'direction': direction, 'digits': m.get('digits', 2)})
    if out.get('enough'):
        _log(data_dir, {'time': now.isoformat(), 'symbol': shown, 'broker': m.get('broker'), 'direction': direction,
                        'stop_distance': stop, 'target_distance': target, 'minutes': minutes,
                        'expectancy_r': out['chosen']['expectancy_r'], 'target': out['chosen']['target'], 'best': out.get('best')})
    return out


def plan_grid(settings, data_dir: Path, body: dict, now: datetime | None = None) -> dict:
    """All 80 settings the time machine weighs for one symbol and side (5 stops x 4 targets x 4 time limits), from the
    bot's automatic stop on the live market. Read-only: the same choice the bot would make with full authority."""
    symbol = str(body.get('symbol') or ''); direction = str(body.get('direction') or '')
    if direction not in ('buy', 'sell'): raise ValueError('İstiqamət buy və ya sell olmalıdır')
    m = market_symbol(data_dir, symbol)
    if m is None: raise ValueError(f'{symbol}: canlı bazar məlumatı yoxdur')
    names = [n for n in dict.fromkeys([m.get('broker'), m.get('symbol'), symbol]) if n]
    logical = next((n for n in names if (Path(data_dir) / 'time_machine' / f'{n}.npz').is_file()), m.get('symbol') or symbol)
    price, stop, _ = levels(m, direction)
    state = tm.live_state((m.get('candles') or {}).get('M1') or [], (m.get('candles') or {}).get('M15') or [])
    try: index = _index(settings, data_dir, logical)
    except LookupError as error: raise ValueError(str(error))
    now = now or datetime.now(timezone.utc)
    slippage = float(settings.config.get('backtest', {}).get('slippage_points', 1.0)) * _point(settings, logical)
    out = tm.plan(index, hour=now.hour, trend=state['trend'], direction=direction, price=price, atr=state['atr'],
                  stop_distance=stop, spread=float(m.get('spread') or 0), slippage_price=slippage)
    cells = [{k: c.get(k) for k in ('minutes', 'stop_name', 'scale', 'ratio', 'expectancy_r', 'target', 'stop', 'win', 'n')}
             for c in out.get('cells', [])]
    best = out.get('best') or {}
    return {'symbol': m.get('symbol') or symbol, 'direction': direction, 'enough': bool(out.get('enough')), 'analogs': out.get('analogs'),
            'match': out.get('match'), 'entry': price, 'stop_distance': stop, 'cells': cells,
            'best': {k: best.get(k) for k in ('minutes', 'stop_name', 'ratio', 'expectancy_r', 'target', 'stop')} if best else None,
            'stops': [n for n, _ in tm.PLAN_STOPS], 'ratios': list(tm.PLAN_RATIOS), 'minutes': list(tm.PLAN_MINUTES)}


def _log(data_dir: Path, row: dict) -> None:
    path = Path(data_dir) / LOG_NAME
    try:
        with path.open('a', encoding='utf-8') as handle: handle.write(json.dumps(row, ensure_ascii=False) + '\n')
        lines = path.read_text(encoding='utf-8').splitlines()
        if len(lines) > 2000: path.write_text('\n'.join(lines[-1000:]) + '\n', encoding='utf-8')
    except OSError:
        pass


def history(data_dir: Path, rows_fn, limit: int = 30, now: datetime | None = None) -> list[dict]:
    """Recent simulations next to what really happened: a trade on the same symbol and side opened within 10 minutes."""
    now = now or datetime.now(timezone.utc)
    try: lines = (Path(data_dir) / LOG_NAME).read_text(encoding='utf-8').splitlines()[-limit:]
    except OSError: return []
    out = []
    for line in reversed(lines):
        try: row = json.loads(line); at = datetime.fromisoformat(row['time'])
        except (ValueError, KeyError): continue
        found = rows_fn("""SELECT status,profit,commission,swap,features FROM trades WHERE symbol=? AND direction=? AND open_time>=? AND open_time<=?
                           ORDER BY open_time LIMIT 1""", (row.get('broker') or row['symbol'], row['direction'], at.isoformat(), (at + timedelta(minutes=10)).isoformat()))
        if found:
            trade = found[0]
            row['real'] = 'açıq' if trade['status'] == 'open' else trade_r(trade)
        else:
            row['real'] = 'gözlənilir' if now - at < timedelta(minutes=10) else 'açılmadı'
        out.append(row)
    return out


def day_trades(rows_fn, day_start_utc: datetime, labels) -> dict:
    """Trades opened or closed in one local day, with net money and R (R from the sized risk, as the guard)."""
    end = day_start_utc + timedelta(days=1)
    s, e = day_start_utc.isoformat(), end.isoformat()
    found = rows_fn("""SELECT ticket,symbol,direction,volume,open_time,close_time,status,profit,commission,swap,strategy,close_reason,features
                       FROM trades WHERE (open_time>=? AND open_time<?) OR (close_time>=? AND close_time<?) ORDER BY open_time""", (s, e, s, e))
    strategy_label, close_label, local = labels
    items, total, wins, losses, total_r = [], 0.0, 0, 0, 0.0
    for t in found:
        net = float(t.get('profit') or 0) + float(t.get('commission') or 0) + float(t.get('swap') or 0)
        try: features = json.loads(t.get('features') or '{}')
        except (TypeError, ValueError): features = {}
        closed = t['status'] == 'closed'
        r = trade_r(t) if closed else None
        if closed:
            total += net; wins += net > 0; losses += net <= 0
            if r is not None and math.isfinite(r): total_r += r
        strategy = str(t.get('strategy') or '')
        items.append({'ticket': t['ticket'], 'time': local(t['open_time']), 'close_time': local(t['close_time']) if t.get('close_time') else None,
                      'symbol': t['symbol'], 'direction': t['direction'], 'volume': t['volume'],
                      'strategy': strategy_label(strategy.replace('manual:', '')), 'manual': bool(features.get('manual')) or strategy.startswith('manual'),
                      'status': t['status'], 'net': net, 'r': r, 'close_reason': close_label(t.get('close_reason')) if closed else 'açıq',
                      'slippage_points': (features.get('execution') or {}).get('slippage_points')})
    return {'items': items, 'closed': wins + losses, 'wins': wins, 'losses': losses, 'net': total, 'r': total_r}


def order_check(market: dict, status: dict, profile: dict, demo: bool, balance: float, today_pnl: float, body: dict, halted: bool) -> dict:
    """The checks the bot will make, shown before the order: ok / warn / fail with a reason each."""
    checks = []
    add = lambda name, state, text: checks.append({'name': name, 'state': state, 'text': text})
    direction = str(body.get('direction') or 'buy'); risk = float(body.get('risk') or 0)
    add('Bot bağlantısı', 'ok' if status.get('mt5_connected') and not status.get('stale') else 'fail',
        'Bot və MT5 işləyir' if status.get('mt5_connected') and not status.get('stale') else 'Bot cavab vermir və ya MT5 bağlı deyil')
    if halted: add('Təcili dayandırma', 'fail', 'HALT aktivdir: heç bir əmr açılmır')
    elif status.get('entries_paused'): add('Pauza', 'ok', 'Botun öz girişləri pauzadadır, sizin əmriniz keçir')
    add('MT5 icazəsi', 'ok' if status.get('trade_allowed') else 'fail', 'Avtomatik ticarətə icazə var' if status.get('trade_allowed') else 'MT5-də avtomatik ticarət bağlıdır')
    limit = abs(float(profile.get('daily_loss_limit_pct') or 0)); used = max(0.0, -today_pnl / balance * 100) if balance else 0.0
    add('Gündəlik zərər limiti', 'fail' if limit and used >= limit else 'ok', f'{used:.1f}% / {limit:g}% istifadə olunub')
    cap = 5.0 if demo else float(profile.get('risk_per_trade_pct') or 0)
    add('Risk', 'warn' if risk > cap else 'ok', f'{risk:g}%' + (f' → {cap:g}%-ə endiriləcək' if risk > cap else f' (tavan {cap:g}%)'))
    try:
        price, stop, target = levels(market, direction, float(body.get('sl') or 0), float(body.get('tp') or 0), str(body.get('scale') or 'Normal'))
    except (ValueError, KeyError, TypeError) as error:
        add('Stop və hədəf', 'fail', str(error)); return {'checks': checks, 'can_open': False}
    rr = target / stop
    add('Qazanc / risk', 'ok' if rr >= 1 else 'warn', f'Hədəf stopun {rr:.2f} qatıdır' + ('' if rr >= 1 else ' (1-dən az)'))
    spread = float(market.get('spread') or 0)
    add('Stop və spred', 'ok' if stop >= 3 * spread else 'warn', f'Stop spredin {stop / spread:.1f} qatıdır' if spread > 0 else 'Spred məlum deyil')
    money_per = float(market.get('money_per_price_lot') or 0); vmin = float(market.get('volume_min') or 0.01)
    volume = None; risk_used = min(risk, cap)
    if money_per > 0 and balance > 0:
        per_lot = stop * money_per; min_pct = per_lot * vmin / balance * 100
        if min_pct <= risk_used:
            volume = max(vmin, math.floor(balance * risk_used / 100 / per_lot / vmin) * vmin)
            add('Lot', 'ok', f'{volume:g} lot · risk ≈ {volume * per_lot:.2f}')
        elif demo and min_pct <= MIN_LOT_PANEL_CAP_PCT:
            volume = vmin; add('Lot', 'warn', f'Minimum lot ({vmin:g}) real riski {min_pct:.2f}% edəcək')
        else:
            add('Lot', 'fail', f'Minimum lot ({vmin:g}) {min_pct:.2f}% risk edir (tavan {MIN_LOT_PANEL_CAP_PCT if demo else risk_used:g}%). Stopu qısaldın')
    return {'checks': checks, 'can_open': not any(c['state'] == 'fail' for c in checks), 'volume': volume,
            'stop_distance': stop, 'target_distance': target, 'entry': price}


def _tail_lines(path: Path, max_bytes: int = 2_000_000) -> list[str]:
    """Last part of a growing log without reading all of it."""
    try:
        with open(path, 'rb') as handle:
            handle.seek(0, 2); size = handle.tell(); handle.seek(max(0, size - max_bytes))
            data = handle.read().decode('utf-8', errors='ignore')
    except OSError:
        return []
    lines = data.splitlines()
    return lines[1:] if size > max_bytes else lines


def time_machine_journal(data_dir: Path, rows_fn, days: int = 7, now: datetime | None = None, labels=None) -> dict:
    """What the time machine decided before each bot entry, and how the trades it let through really ended."""
    now = now or datetime.now(timezone.utc); since = now - timedelta(days=max(1, int(days)))
    decisions, counts = [], {'opened': 0, 'skipped': 0}
    for line in _tail_lines(Path(data_dir) / LOG_NAME):
        try: row = json.loads(line)
        except ValueError: continue
        if row.get('source') != 'bot': continue
        try: at = datetime.fromisoformat(str(row.get('time')))
        except ValueError: continue
        if at < since: continue
        skipped = row.get('action') == 'skip'
        counts['skipped' if skipped else 'opened'] += 1
        decisions.append({'time': row.get('time'), 'symbol': row.get('symbol'), 'direction': row.get('direction'), 'skipped': skipped,
                          'expectancy_r': row.get('expectancy_r'), 'target': row.get('target'), 'best': row.get('best'), 'reason': row.get('reason')})
    decisions.reverse()
    strategy_label = (labels or {}).get('strategy', lambda s: s); close_label = (labels or {}).get('close', lambda s: s)
    trades = []
    for t in rows_fn("""SELECT ticket,symbol,direction,open_time,close_time,status,profit,commission,swap,strategy,close_reason,features
                        FROM trades WHERE open_time>=? AND features LIKE '%time_machine%' ORDER BY open_time DESC LIMIT 300""", (since.isoformat(),)):
        try: info = (json.loads(t.get('features') or '{}') or {}).get('time_machine') or {}
        except (TypeError, ValueError): info = {}
        if not info.get('used'): continue
        closed = t['status'] == 'closed'; r = trade_r(t) if closed else None
        best = info.get('best') or {}
        trades.append({'ticket': t['ticket'], 'symbol': t['symbol'], 'direction': t['direction'], 'open_time': t['open_time'],
                       'strategy': strategy_label(str(t.get('strategy') or '')), 'status': t['status'],
                       'predicted_r': info.get('expectancy_r'), 'target_rate': info.get('target'),
                       'choice': info.get('choice') or (f"{best.get('stop')} · {best.get('ratio')}×" if best else None),
                       'hold_minutes': info.get('hold_minutes'), 'full': bool(info.get('plain_exit')),
                       'actual_r': r, 'close_reason': close_label(t.get('close_reason')) if closed else 'açıq'})
    done = [x for x in trades if x['actual_r'] is not None and x['predicted_r'] is not None and math.isfinite(x['actual_r'])]
    summary = {'decisions': len(decisions), **counts, 'trades': len(trades), 'closed': len(done)}
    if done:
        pred = [float(x['predicted_r']) for x in done]; real = [float(x['actual_r']) for x in done]
        summary.update({'predicted_mean': sum(pred) / len(pred), 'actual_mean': sum(real) / len(real), 'actual_total': sum(real),
                        'wins': sum(1 for v in real if v > 0)})
    return {'summary': summary, 'decisions': decisions[:150], 'trades': trades}


PIPELINE_STAGES = [
    ('market', 'Bazar', 'Fokus alətlərin canlı qiyməti və şamları oxunur'),
    ('filter', 'Filtr', 'Spred, köhnə qiymət, sessiya və hərəkət ölçüsü yoxlanır'),
    ('strategy', 'Strategiya', 'Açıq strategiyalar siqnal axtarır'),
    ('checks', 'Yoxlama', 'Taymfreym razılığı, keşikçi, korrelyasiya və limitlər'),
    ('time_machine', 'Zaman maşını', 'Keçmişdə oxşar anlar simulyasiya olunur; müsbət deyilsə dayanır'),
    ('risk', 'Risk və lot', 'Lot hesablanır, marja və xərc yoxlanır'),
    ('order', 'Əmr', 'Əmr brokerə göndərilir'),
    ('manage', 'İdarə', 'Açıq mövqe stop, hədəf və vaxtla izlənir'),
]
_RISK_WORDS = ('risk', 'margin', 'marja', 'cost', 'xərc', 'lot', 'volume', 'reward', 'exposure', 'open position', 'max open', 'limit', 'cap ', 'drawdown', 'loss')
_ORDER_WORDS = ('broker', 'order', 'retcode', 'requote', 'rejected by', 'send failed', 'fill')


def pipeline_stage_of(reason: str | None, taken: bool) -> int:
    """How far a candidate got: index of the stage where it stopped (7 = opened and managed)."""
    if taken: return 7
    text = str(reason or '').lower()
    if text.startswith('time machine') or 'zaman maşını' in text: return 4
    if any(word in text for word in _ORDER_WORDS): return 6
    if any(word in text for word in _RISK_WORDS): return 5
    return 3


def pipeline(rows_fn, data_dir: Path, now: datetime | None = None, minutes: int = 60, translate=lambda s: s, label=lambda s: s) -> dict:
    """Live view of the bot's decision chain: last cycle and the last `minutes`, plus every recent candidate's path."""
    now = now or datetime.now(timezone.utc); since = (now - timedelta(minutes=minutes)).isoformat()
    def as_dict(text):
        try: value = json.loads(text or '{}'); return value if isinstance(value, dict) else {}
        except (TypeError, ValueError): return {}
    cycles = rows_fn('SELECT * FROM scan_funnel WHERE time>=? ORDER BY time DESC LIMIT 400', (since,))
    last = cycles[0] if cycles else None
    signals = rows_fn("""SELECT time,symbol,strategy,direction,taken,skip_reason FROM signals WHERE time>=? AND strategy NOT LIKE 'manual%'
                         ORDER BY time DESC LIMIT 3000""", (since,))
    stopped = [0] * 8; reasons = [dict() for _ in range(8)]
    for s in signals:
        stage = pipeline_stage_of(s.get('skip_reason'), bool(s.get('taken')))
        stopped[stage] += 1
        if stage < 7:
            key = translate(str(s.get('skip_reason') or '')).split(':')[0][:90] if stage != 4 else 'zaman maşını: ' + translate(str(s.get('skip_reason') or '')).split(':', 1)[-1].strip()[:80]
            reasons[stage][key] = reasons[stage].get(key, 0) + 1
    scanned = sum(int(c.get('symbols_scanned') or 0) for c in cycles); filtered = sum(int(c.get('filters_passed') or 0) for c in cycles)
    candidates = len(signals)
    reached = [scanned, filtered, candidates]
    left = candidates
    for stage in (3, 4, 5, 6):
        left -= stopped[stage]; reached.append(max(0, left))
    open_now = rows_fn("SELECT COUNT(*) n FROM trades WHERE status='open'")
    reached[6] = stopped[7]                                     # orders sent and filled
    reached.append(int(open_now[0]['n']) if open_now else 0)    # positions being managed now
    filter_rej = {}
    for c in cycles:
        for k, v in as_dict(c.get('filter_rejections')).items():
            try: filter_rej[translate(str(k))] = filter_rej.get(translate(str(k)), 0) + int(v)
            except (TypeError, ValueError): pass
    reasons[1] = filter_rej
    stages = []
    for i, (key, name, text) in enumerate(PIPELINE_STAGES):
        top = sorted(reasons[i].items(), key=lambda kv: -kv[1])[:5]
        stages.append({'key': key, 'name': name, 'text': text, 'hour': reached[i], 'stopped_here': stopped[i] if i >= 3 else None,
                       'reasons': [{'reason': r, 'count': n} for r, n in top]})
    if last:
        stages[0]['last'] = int(last.get('symbols_scanned') or 0); stages[1]['last'] = int(last.get('filters_passed') or 0)
        stages[2]['last'] = int(last.get('signals') or 0); stages[5]['last'] = int(last.get('passed_risk') or 0); stages[6]['last'] = int(last.get('orders') or 0)
    path = []
    for s in signals[:25]:
        stage = pipeline_stage_of(s.get('skip_reason'), bool(s.get('taken')))
        path.append({'time': s['time'], 'symbol': s['symbol'], 'strategy': label(str(s.get('strategy') or '')), 'direction': s['direction'],
                     'stage': stage, 'taken': bool(s.get('taken')), 'reason': translate(str(s.get('skip_reason') or ''))})
    last_at = last.get('time') if last else None
    age = None
    try: age = (now - datetime.fromisoformat(str(last_at).replace('Z', '+00:00'))).total_seconds() if last_at else None
    except ValueError: pass
    return {'minutes': minutes, 'cycles': len(cycles), 'last_cycle': last_at, 'last_cycle_age': age, 'stages': stages, 'candidates': path}


def _when(value) -> datetime | None:
    try:
        at = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        return at if at.tzinfo else at.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


REASONS_AZ = {
    'conditions_not_met': 'şərt yaranmayıb', 'insufficient_bars': 'şam azdır', 'indicator_values_not_ready': 'göstəricilər hazır deyil',
    'invalid_atr': 'ATR yoxdur', 'missing_required_timeframe': 'taymfreym yoxdur', 'required_timeframe_missing': 'taymfreym yoxdur',
    'adx_below_minimum': 'trend gücü (ADX) zəifdir', 'atr_expansion_below_minimum': 'volatillik genişlənmir', 'below_trend_filter': 'trend filtri altında',
    'five_day_atr_percentile_not_ready': '5 günlük ATR hazır deyil', 'higher_timeframe_trend_not_aligned': 'böyük taymfreym trendi uyğun deyil',
    'insufficient_range_history': 'diapazon tarixi azdır', 'no_asian_range': 'Asiya diapazonu yoxdur', 'no_breakout': 'qırılma yoxdur',
    'no_directional_momentum': 'istiqamətli impuls yoxdur', 'no_donchian_breakout': 'Donchian qırılması yoxdur', 'no_momentum_shift': 'impuls dəyişmir',
    'no_orb_range': 'açılış diapazonu yoxdur', 'no_pullback': 'geri çəkilmə yoxdur', 'no_vwap_deviation': 'VWAP-dan uzaqlaşma yoxdur',
    'not_near_support_or_resistance': 'dəstək/müqavimətə yaxın deyil', 'outside_window': 'vaxt pəncərəsindən kənar',
    'price_inside_bollinger_bands': 'qiymət Bollinger zolağının içindədir', 'pullback_not_confirmed': 'geri çəkilmə təsdiqlənməyib',
    'range_not_broken': 'diapazon qırılmayıb', 'rsi_confirmation_failed': 'RSI təsdiqləmir', 'rsi_not_overbought': 'RSI həddən artıq alınmayıb',
    'rsi_not_oversold': 'RSI həddən artıq satılmayıb', 'sma_trend_filter_block': 'SMA trend filtri bağlayır', 'spread_too_large_vs_target': 'spred hədəfə görə böyükdür',
    'news_filter': 'xəbər filtri', 'confidence_below_minimum': 'etibarlılıq aşağıdır', 'mtf_disagreement': 'taymfreymlər razı deyil',
    'outside trading hours': 'ticarət saatından kənar', 'tick unavailable': 'qiymət gəlmir (bazar bağlı?)', 'global protection pause': 'ümumi qoruma fasiləsi',
    'spread above 24h median limit': 'spred 24 saatlıq normadan yuxarı', 'spread too high relative to recent volatility': 'spred hərəkətə görə böyükdür',
    'recent movement unavailable': 'son hərəkət məlum deyil', 'movement indicators unavailable': 'hərəkət göstəriciləri yoxdur',
}


def reason_az(code, translate=lambda s: s) -> str:
    text = str(code or '')
    return REASONS_AZ.get(text) or next((v for k, v in REASONS_AZ.items() if text.startswith(k)), None) or translate(text)


_HIST: dict[str, tuple[float, float, list]] = {}


def _history_closes(folders, symbol: str, since: datetime) -> list:
    """Recent one-minute closes from the bot's own history files (read the close column only, cached two minutes)."""
    import re
    import time as _time
    name = re.sub(r'[^A-Za-z0-9_.-]', '_', str(symbol))
    path = next((Path(f) / f'{name}_M1.parquet' for f in folders if (Path(f) / f'{name}_M1.parquet').is_file()), None)
    if path is None: return []
    stamp = path.stat().st_mtime; cached = _HIST.get(str(path))
    if cached and (cached[0] == stamp or _time.time() - cached[1] < 120) and cached[2] and cached[2][0][0] <= since:
        return [x for x in cached[2] if x[0] >= since]
    try:
        from .. import parquet_compat
        frame = parquet_compat.read_parquet(path, columns=['close'])
    except Exception:
        return []
    start = datetime.now(timezone.utc) - timedelta(days=8)
    frame = frame[frame.index >= start]
    series = [(t.to_pydatetime(), float(c)) for t, c in zip(frame.index, frame['close'])]
    with _LOCK:
        if len(_HIST) >= 6: _HIST.pop(next(iter(_HIST)))
        _HIST[str(path)] = (stamp, _time.time(), series)
    return [x for x in series if x[0] >= since]


def flow(rows_fn, data_dir: Path, now: datetime | None = None, minutes: int = 120, translate=lambda s: s, label=lambda s: s,
         limit: int = 240, history_dirs=()) -> dict:
    """Axın page: every recent candidate and what the price did after it, in R (1R = its stop distance).

    Paths come from the bot's market file (last 120 one-minute bars per focus symbol), so a candidate older than
    that has no path. Repeats of the same symbol/strategy/side within 15 minutes count once (the first one)."""
    now = now or datetime.now(timezone.utc); since = (now - timedelta(minutes=minutes)).isoformat()
    try: market = json.loads((Path(data_dir) / 'market.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): market = {}
    bars = {}
    for s in market.get('symbols', []):
        series = [(t, float(b['c'])) for b in ((s.get('candles') or {}).get('M1') or []) if b.get('c') is not None and (t := _when(b.get('t')))]
        for name in (s.get('symbol'), s.get('broker')):
            if name: bars[name] = series
    sql = """SELECT id,time,symbol,strategy,direction,entry,sl,tp,taken,skip_reason FROM signals
             WHERE time>=? AND strategy NOT LIKE 'manual%' AND entry IS NOT NULL AND sl IS NOT NULL ORDER BY time DESC LIMIT 5000"""
    signals = list(reversed(rows_fn(sql, (since,)))); extended = None
    if len(signals) < 10:                                   # quiet market: show the last candidates of the past week instead
        week = rows_fn(sql.replace('LIMIT 5000', 'LIMIT 400'), ((now - timedelta(days=7)).isoformat(),))
        if len(week) > len(signals):
            signals = list(reversed(week)); extended = signals[0]['time'] if signals else None
    seen: dict[tuple, datetime] = {}; out = []
    for s in signals:
        at = _when(s.get('time'))
        if at is None: continue
        key = (s['symbol'], s['strategy'], s['direction'], bool(s.get('taken')))
        if key in seen and (at - seen[key]).total_seconds() < 900: continue
        seen[key] = at
        try: entry = float(s['entry']); stop = abs(entry - float(s['sl']))
        except (TypeError, ValueError): continue
        if stop <= 0: continue
        sign = 1.0 if s['direction'] == 'buy' else -1.0
        series = bars.get(s['symbol'], [])
        if not series or series[0][0] > at:                 # older than the live file: take the bot's history files
            series = _history_closes(history_dirs, s['symbol'], at - timedelta(minutes=1)) if history_dirs else []
        path = [round((c - entry) * sign / stop, 3) for t, c in series if t >= at][:120]
        target = None
        try: target = abs(float(s['tp']) - entry) / stop if s.get('tp') is not None else None
        except (TypeError, ValueError): pass
        stage = pipeline_stage_of(s.get('skip_reason'), bool(s.get('taken')))
        out.append({'id': s['id'], 'time': s['time'], 'symbol': s['symbol'], 'strategy': label(str(s.get('strategy') or '')),
                    'direction': s['direction'], 'taken': bool(s.get('taken')), 'stage': stage, 'target_r': target,
                    'reason': translate(str(s.get('skip_reason') or '')), 'path': path,
                    'now_r': path[-1] if path else None, 'best_r': max(path) if path else None, 'worst_r': min(path) if path else None,
                    'age_minutes': round((now - at).total_seconds() / 60, 1)})
    out = out[-limit:]
    with_path = [c for c in out if c['path']]
    summary = {'candidates': len(out), 'with_path': len(with_path), 'opened': sum(1 for c in out if c['taken']),
               'up': sum(1 for c in with_path if c['now_r'] > 0), 'down': sum(1 for c in with_path if c['now_r'] <= 0),
               'by_stage': [sum(1 for c in out if c['stage'] == i) for i in range(8)]}
    for group, flag in (('opened', True), ('held', False)):
        done = [c['now_r'] for c in with_path if c['taken'] == flag]
        summary[group + '_mean_r'] = sum(done) / len(done) if done else None
    return {'minutes': minutes, 'updated_at': market.get('updated_at'), 'summary': summary, 'candidates': out, 'extended_from': extended,
            'stages': [{'key': k, 'name': n} for k, n, _ in PIPELINE_STAGES]}


def flow_live(rows_fn, data_dir: Path, now: datetime | None = None, translate=lambda s: s, label=lambda s: s) -> dict:
    """What the bot is doing right now, also when nothing trades: every scan cycle of the last hour with its reasons,
    each focus symbol's live state (open or closed, price, spread, trend, the time machine's view), and why each
    strategy found nothing in the last cycle."""
    now = now or datetime.now(timezone.utc)
    def as_dict(text):
        try: value = json.loads(text or '{}'); return value if isinstance(value, dict) else {}
        except (TypeError, ValueError): return {}
    cycles = []
    for c in rows_fn('SELECT * FROM scan_funnel WHERE time>=? ORDER BY time DESC LIMIT 240', ((now - timedelta(minutes=60)).isoformat(),)):
        reasons = {}
        for field in ('filter_rejections', 'signal_rejections', 'risk_rejections', 'order_rejections'):
            for k, v in as_dict(c.get(field)).items():
                if isinstance(v, dict):                     # per strategy
                    for kk, vv in v.items(): reasons[reason_az(kk, translate)] = reasons.get(reason_az(kk, translate), 0) + int(vv or 0)
                else:
                    try: reasons[reason_az(k, translate)] = reasons.get(reason_az(k, translate), 0) + int(v)
                    except (TypeError, ValueError): pass
        top = sorted(reasons.items(), key=lambda kv: -kv[1])[:3]
        cycles.append({'time': c['time'], 'scanned': int(c.get('symbols_scanned') or 0), 'filtered': int(c.get('filters_passed') or 0),
                       'signals': int(c.get('signals') or 0), 'risk': int(c.get('passed_risk') or 0), 'orders': int(c.get('orders') or 0),
                       'reasons': [{'reason': r, 'count': n} for r, n in top]})
    cycles.reverse()
    status = (rows_fn('SELECT time,cycle,scan_seconds,scan_groups_open,strategy_diagnostics,scan_rejections FROM bot_status WHERE id=1') or [{}])[0]
    strategies = []
    for name, counts in as_dict(status.get('strategy_diagnostics')).items():
        if not isinstance(counts, dict): continue
        top = sorted(((reason_az(k, translate), int(v or 0)) for k, v in counts.items()), key=lambda kv: -kv[1])[:3]
        strategies.append({'name': label(str(name)), 'reasons': [{'reason': r, 'count': n} for r, n in top]})
    try: market = json.loads((Path(data_dir) / 'market.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): market = {}
    try: board = {s.get('symbol'): s for s in json.loads((Path(data_dir) / 'simulations_live.json').read_text(encoding='utf-8')).get('symbols', [])}
    except (OSError, ValueError): board = {}
    symbols = []
    for s in market.get('symbols', []):
        m1 = (s.get('candles') or {}).get('M1') or []
        last = _when(m1[-1].get('t')) if m1 else None
        age = (now - last).total_seconds() / 60 if last else None
        closes = [float(b['c']) for b in m1 if b.get('c') is not None]
        tm_row = board.get(s.get('symbol')) or {}
        sides = {}
        for side, row in (tm_row.get('sides') or {}).items():
            plan = row.get('plan') or {}
            sides[side] = {'expectancy_r': (row.get('chosen') or {}).get('expectancy_r'), 'plan_r': plan.get('expectancy_r'), 'opens': plan.get('opens'),
                           'choice': f"{plan['stop']} · {plan['ratio']}× · {plan['minutes']}d" if plan else None}
        change = (closes[-1] / closes[0] - 1) * 100 if len(closes) > 1 and closes[0] else None
        symbols.append({'symbol': s.get('symbol'), 'broker': s.get('broker'), 'price': closes[-1] if closes else s.get('bid'), 'digits': s.get('digits', 2),
                        'spread': s.get('spread'), 'bar_age_minutes': age, 'open': age is not None and age < 5, 'closes': closes[-120:], 'change_pct': change,
                        'trend': (s.get('view') or {}).get('trend'), 'view': (s.get('view') or {}).get('text'), 'time_machine': sides,
                        'signals': len(s.get('signals') or [])})
    last_at = cycles[-1]['time'] if cycles else status.get('time')
    try: age = (now - datetime.fromisoformat(str(last_at).replace('Z', '+00:00'))).total_seconds() if last_at else None
    except ValueError: age = None
    gaps = [((_when(b['time']) or now) - (_when(a['time']) or now)).total_seconds() for a, b in zip(cycles, cycles[1:])]
    # threads: every symbol of every cycle (last 60 cycles) and the stage where it stopped (1 filter … 7 opened)
    sigs = rows_fn("""SELECT time,taken,skip_reason FROM signals WHERE time>=? AND strategy NOT LIKE 'manual%' ORDER BY time""",
                   ((now - timedelta(minutes=61)).isoformat(),))
    recent = cycles[-60:]; stamps = [_when(c['time']) for c in recent]; per = [[] for _ in recent]
    for sg in sigs:
        at = _when(sg.get('time'))
        if at is None or not stamps: continue
        k = next((i for i, t in enumerate(stamps) if t and t >= at), len(stamps) - 1)   # the cycle that wrote it
        per[k].append(pipeline_stage_of(sg.get('skip_reason'), bool(sg.get('taken'))))
    threads = []
    for i, c in enumerate(recent):
        stages = sorted(per[i])[:max(0, c['filtered'])]
        threads += [[i, 1]] * max(0, c['scanned'] - c['filtered'])
        threads += [[i, 2]] * max(0, c['filtered'] - len(stages))
        threads += [[i, st] for st in stages]
    return {'now': now.isoformat(), 'last_cycle': last_at, 'last_cycle_age': age, 'cycle_number': status.get('cycle'), 'threads': threads,
            'cycle_seconds': status.get('scan_seconds'), 'interval_seconds': (sorted(gaps)[len(gaps) // 2] if gaps else None),
            'groups_open': as_dict(status.get('scan_groups_open')), 'market_updated_at': market.get('updated_at'),
            'cycles': cycles, 'strategies': strategies, 'symbols': symbols}


_M1: dict = {}


def _m1_series(data_dir: Path, symbol: str, days: int = 16):
    """High/low/close of the bot's own one-minute history (data/history), last `days` days, cached by file time."""
    import numpy as np
    path = Path(data_dir) / 'history' / f'{symbol}_M1.parquet'
    if not path.is_file(): return None
    stamp = path.stat().st_mtime; hit = _M1.get(symbol)
    if hit and hit[0] == stamp: return hit[1]
    try:
        from .. import parquet_compat
        frame = parquet_compat.read_parquet(path, columns=['high', 'low', 'close'])
    except Exception:
        return None
    frame = frame[frame.index >= frame.index[-1] - timedelta(days=days)] if len(frame) else frame
    series = (frame.index.tz_convert(None).to_numpy().astype('datetime64[ns]').astype(np.int64), frame['high'].to_numpy(float),
              frame['low'].to_numpy(float), frame['close'].to_numpy(float))
    with _LOCK:
        if len(_M1) >= 6: _M1.pop(next(iter(_M1)))
        _M1[symbol] = (stamp, series)
    return series


def replay_r(series, start: datetime, direction: str, entry: float, stop: float, target: float, minutes: int, spread: float = 0.0):
    """What a trade with this stop/target distance and time limit returned in R on the real bars after `start`
    (stop counted first when both are touched in one bar; minus the spread). None when the bars are not there yet."""
    import numpy as np
    if series is None or not (stop > 0 and target > 0 and minutes > 0): return None
    t, h, l, c = series
    s = int(np.datetime64(start.astimezone(timezone.utc).replace(tzinfo=None), 'ns').astype(np.int64))
    i0 = int(np.searchsorted(t, s, side='left')); i1 = i0 + int(minutes)
    if i0 >= len(t) or i1 > len(t) or t[min(i1, len(t)) - 1] - s > (minutes + 90) * 60_000_000_000: return None
    up = direction == 'buy'
    for i in range(i0, i1):
        if (l[i] <= entry - stop) if up else (h[i] >= entry + stop): return -1.0 - spread / stop
        if (h[i] >= entry + target) if up else (l[i] <= entry - target): return target / stop - spread / stop
    move = (c[i1 - 1] - entry) if up else (entry - c[i1 - 1])
    return move / stop - spread / stop


def hakim_outcomes(items: list, data_dir: Path) -> dict:
    """Adds `outcome` (R of Hakim's choice and of the time machine's, played on the real bars) to each decision."""
    tot = {'hakim_r': 0.0, 'hakim_n': 0, 'tm_r': 0.0, 'tm_n': 0}
    for row in items:
        out = {'hakim': None, 'tm': None}
        at = _when(row.get('time')); entry = row.get('entry'); sym = str(row.get('symbol') or '')
        if at is None or entry is None: row['outcome'] = out; continue
        series = _m1_series(data_dir, sym); spread = float(row.get('spread') or 0)
        hk = row.get('hakim') or {}; cell = hk.get('cell') or {}
        if hk.get('action') == 'open' and cell.get('stop_distance'):
            out['hakim'] = replay_r(series, at, row.get('direction'), float(entry), float(cell['stop_distance']), float(cell['target_distance']),
                                    int(cell.get('minutes') or 0), spread)
        tm = row.get('tm') or {}
        if tm.get('action') in ('levels', 'open') and tm.get('sl') is not None and tm.get('tp') is not None:
            out['tm'] = replay_r(series, at, row.get('direction'), float(entry), abs(float(entry) - float(tm['sl'])), abs(float(tm['tp']) - float(entry)),
                                 int(tm.get('hold_minutes') or 30), spread)
        for k in ('hakim', 'tm'):
            if out[k] is not None: tot[f'{k}_r'] += out[k]; tot[f'{k}_n'] += 1
        row['outcome'] = out
    return tot
