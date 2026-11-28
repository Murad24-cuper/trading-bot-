"""The eleven office workers. Each has one job; the four of the first wave act (Guard, Technician, Risk manager
through the bot's own risk checks, Judge through Hakim/the time machine), the others advise on the board.

Every agent works from `ctx`, a small view of the running bot (see runtime.py), never from the bot internals."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from .core import Agent
from .sim import GuardParams, guard_action, replay


def _f(value, default=0.0):
    try: return float(value)
    except (TypeError, ValueError): return default


def _features(row) -> dict:
    try: return json.loads((row or {}).get('features') or '{}')
    except (TypeError, ValueError): return {}


# ---------------------------------------------------------------- 6. Guard (acts)
class Guard(Agent):
    name = 'muhafizeci'; title = 'Mühafizəçi'; role = 'Açıq mövqelər: qazanc kilidi və erkən çıxış'
    PARAMS = {'lock_start_r': (0.5, 0.3, 1.0), 'lock_keep': (0.5, 0.4, 0.8), 'early_enabled': (0.0, 0.0, 1.0),
              'early_minutes': (20.0, 10.0, 60.0), 'early_exit_r': (-0.5, -0.8, -0.3)}

    def params(self) -> GuardParams:
        return GuardParams(lock_start_r=self.p('lock_start_r'), lock_keep=self.p('lock_keep'), early_enabled=self.p('early_enabled') >= 0.5,
                           early_minutes=self.p('early_minutes'), early_exit_r=self.p('early_exit_r'))

    def __init__(self, office):
        super().__init__(office); self._advised: dict[int, str] = {}

    def run(self, ctx):
        p = self.params(); acted = watched = 0; lines = []
        for pos, row in ctx.open_positions():
            feats = _features(row)
            if feats.get('manual_unmanaged') or str(row.get('strategy', '')).startswith('manual'): continue
            tick = ctx.tick(pos.symbol)
            if tick is None: continue
            direction = 'buy' if pos.type == ctx.mt5.POSITION_TYPE_BUY else 'sell'
            current = float(tick.bid if direction == 'buy' else tick.ask); entry = float(pos.price_open)
            risk = _f(row.get('initial_risk')) or abs(entry - _f(row.get('sl') or pos.sl))
            if risk <= 0: continue
            watched += 1
            spread = max(0.0, float(tick.ask) - float(tick.bid))
            age = ctx.age_minutes(pos)
            act = guard_action(direction, entry, current, risk, _f(row.get('peak_favorable_r')), age, _f(pos.sl), spread, p)
            cur_r = (1 if direction == 'buy' else -1) * (current - entry) / risk
            lines.append(f'{pos.symbol} {cur_r:+.2f}R')
            if not act: continue
            kind, new_sl, why = act
            key = f'{kind}:{round(new_sl, 6) if new_sl else ""}'
            if self._advised.get(int(pos.ticket)) == key: continue
            self._advised[int(pos.ticket)] = key
            ctx_info = {'symbol': pos.symbol, 'direction': direction, 'entry': entry, 'risk': risk, 'current_r': round(cur_r, 3),
                        'peak_r': round(max(_f(row.get('peak_favorable_r')), cur_r), 3), 'stop_before': _f(pos.sl), 'tp': _f(pos.tp),
                        'age_minutes': round(age, 1), 'hold_minutes': ctx.hold_minutes(row), 'cost': spread, 'new_stop': new_sl}
            done = False
            if self.can_act():
                if kind == 'lock': done = bool(ctx.executor.modify_sl_tp(int(pos.ticket), float(new_sl), _f(pos.tp)))
                else: done = bool(getattr(ctx.executor.close_position(int(pos.ticket), 'early_exit'), 'success', False))
                if done: acted += 1; ctx.notify(f'office_guard_{pos.ticket}_{kind}', f'🛡 Mühafizəçi · {pos.symbol}: {why}')
            self.office.decide(self.name, kind, pos.symbol, 'lock' if kind == 'lock' else 'exit',
                               why if done or not self.can_act() else why + ' (broker qəbul etmədi)', ctx_info, acted=done, ticket=int(pos.ticket))
        live = {int(pos.ticket) for pos, _ in ctx.open_positions()}
        for t in [t for t in self._advised if t not in live]: self._advised.pop(t, None)
        self.say('working' if watched else 'idle', (f'{watched} mövqe izlənir: ' + ', '.join(lines[:4])) if watched else 'Açıq mövqe yoxdur')
        return acted


# ---------------------------------------------------------------- 8. Technician (acts)
class Technician(Agent):
    name = 'texnik'; title = 'Texnik'; role = 'MT5 bağlantısı, xətalar, avtomatik PAUSE-dan bərpa'
    PARAMS = {'resume_after_minutes': (15.0, 10.0, 120.0), 'max_resumes_per_day': (2.0, 0.0, 3.0)}

    def run(self, ctx):
        status = ctx.status(); stop = ctx.root / 'STOP'
        if stop.is_file():
            text = stop.read_text(encoding='utf-8', errors='replace').upper()
            auto = ctx.last_auto_pause()
            if 'PAUSE' in text and auto and not ctx.manual_pause_after(auto['time']):
                age = (ctx.now - datetime.fromisoformat(auto['time'])).total_seconds() / 60
                today = datetime.now(timezone.utc).date().isoformat()   # journal times are written with the real clock
                done_today = sum(1 for d in self.office.recent(50, self.name) if d['action'] == 'resume' and d['acted'] and d['time'][:10] == today)
                healthy = bool(status.get('mt5_connected')) and bool(status.get('trade_allowed'))
                if healthy and age >= self.p('resume_after_minutes') and done_today < int(self.p('max_resumes_per_day')):
                    why = f'avtomatik PAUSE {age:.0f} dəq əvvəl ({auto["message"][:80]}); MT5 bağlıdır, ticarətə icazə var'
                    acted = False
                    if self.can_act():
                        stop.unlink(missing_ok=True); acted = True
                        ctx.notify('office_tech_resume', f'🔧 Texnik: girişlər bərpa edildi — {why}')
                    self.office.decide(self.name, 'pause', 'STOP', 'resume', why, {'pause_minutes': round(age, 1)}, acted=acted)
                    self.say('working', 'Girişlər bərpa edildi' if acted else 'Bərpa təklif edirəm (müdaxilə söndürülüb)'); return
                self.say('alert', f'Avtomatik PAUSE ({age:.0f} dəq): ' + ('gözləyirəm' if healthy else 'MT5 hazır deyil')); return
            self.say('alert', 'STOP faylı var (əl ilə dayandırılıb): toxunmuram'); return
        if not status.get('mt5_connected'): self.say('alert', 'MT5 bağlantısı yoxdur'); return
        self.say('working', f"Hər şey qaydasındadır · dövr {status.get('cycle')} · ticarət icazəsi {'var' if status.get('trade_allowed') else 'yox'}")


# ---------------------------------------------------------------- 7. Risk manager (acts through the bot's risk checks; not learnable)
class RiskManager(Agent):
    name = 'risk'; title = 'Risk meneceri'; role = 'Sərt limitlər: risk 1%, gündəlik və həftəlik limit'
    PARAMS = {}

    def run(self, ctx):
        equity = _f(ctx.status().get('equity')); heavy = []
        if equity > 0:
            for pos, row in ctx.open_positions():
                info = ctx.symbol_info(pos.symbol)
                if info is None or not pos.sl: continue
                from ..symbol_spec import distance_to_money
                money = distance_to_money(info, float(pos.price_open) - float(pos.sl), float(pos.volume), 'loss')
                if money <= 0: continue
                pct = 100 * money / equity
                if pct > 1.35:
                    heavy.append(f'{pos.symbol} {pct:.1f}%')
                    if not self.office.has_decision(self.name, 'heavy', int(pos.ticket)):
                        self.office.decide(self.name, 'heavy', pos.symbol, 'warn', f'açıq risk {pct:.2f}% (hədd 1%); çox güman min lot səbəbindən',
                                           {'risk_pct': pct, 'volume': float(pos.volume)}, ticket=int(pos.ticket))
        self.say('alert' if heavy else 'working', ('Risk 1%-dən böyükdür: ' + ', '.join(heavy)) if heavy else 'Bütün açıq risklər limitdədir')

    def observe(self, ctx, symbol, strategy, reason):
        self.office.decide(self.name, 'veto', symbol, 'block', reason, {'strategy': strategy}, acted=True)


# ---------------------------------------------------------------- 5. Judge (acts through Hakim / the time machine)
class Judge(Agent):
    name = 'hakim'; title = 'Hakim'; role = 'Girişi təsdiqləyir və ya rədd edir, stop/hədəf/vaxt seçir'
    PARAMS = {}

    def run(self, ctx):
        n = 0
        for pos, row in ctx.open_positions():
            if str(row.get('strategy', '')).startswith('manual') or self.office.has_decision(self.name, 'entry', int(pos.ticket)): continue
            tm = _features(row).get('time_machine') or {}
            self.office.decide(self.name, 'entry', pos.symbol, 'open', tm.get('reason') or 'zaman maşını qeydi yoxdur',
                               {'choice': tm.get('choice'), 'expectancy_r': tm.get('expectancy_r'), 'strategy': row.get('strategy'),
                                'direction': row.get('direction'), 'entry': row.get('open_price')}, acted=True, ticket=int(pos.ticket))
            n += 1
        last = self.office.recent(1, self.name)
        self.say('working', (f"Son qərar: {last[0]['subject']} {last[0]['action']} · {last[0]['reason'][:70]}") if last else 'Siqnal gözləyirəm')

    def observe(self, ctx, symbol, strategy, reason):
        self.office.decide(self.name, 'skip', symbol, 'skip', reason, {'strategy': strategy}, acted=True)


# ---------------------------------------------------------------- 9. Accountant (grades decisions: the mistake book)
class Accountant(Agent):
    name = 'muhasib'; title = 'Mühasib'; role = 'Nəticələri hesablayır, qərarları qiymətləndirir (səhv dəftəri)'
    PARAMS = {}
    EVERY = 600

    def run(self, ctx):
        graded = 0
        for row in ctx.closed_trades_since(ctx.now - timedelta(days=3)):
            pending = self.office.unresolved(int(row['ticket']))
            if not pending: continue
            entry, close = _f(row.get('open_price')), _f(row.get('close_price')); risk = _f(row.get('initial_risk'))
            sign = 1.0 if row.get('direction') == 'buy' else -1.0
            actual = sign * (close - entry) / risk if risk > 0 and close else None
            for d in pending:
                verdict, mistake, out = self.grade(ctx, d, row, actual)
                if verdict is None: continue
                self.office.resolve(d['id'], out, verdict, mistake); graded += 1
        stats = self.office.snapshot(0)['stats']
        book = ', '.join(f"{k} {int(v['mistakes'] or 0)}" for k, v in stats.items() if v.get('mistakes'))
        self.say('working', f'{graded} qərar qiymətləndirildi' if graded else ('Səhv dəftəri: ' + book) if book else 'Hələ səhv yoxdur')

    def grade(self, ctx, d, row, actual):
        if d['agent'] == 'hakim' and d['kind'] == 'entry':
            if actual is None: return 'unknown', '', None
            return ('right', '', actual) if actual > 0 else ('wrong', f'təsdiqlədi, nəticə {actual:+.2f}R', actual)
        if d['agent'] == 'muhafizeci' and d['acted']:
            c = json.loads(d['context'] or '{}'); started = datetime.fromisoformat(d['time'])
            bars = ctx.m1_after(row['symbol'], started)
            if bars is None or actual is None:
                return ('unknown', '', actual) if (ctx.now - started) > timedelta(days=2) else (None, '', None)
            hold_left = max(1, int((c.get('hold_minutes') or 120) - (c.get('age_minutes') or 0)))
            cf = replay(c['direction'], c['entry'], c['stop_before'] or (c['entry'] - c['risk'] if c['direction'] == 'buy' else c['entry'] + c['risk']),
                        c['tp'] or (c['entry'] + 3 * c['risk'] if c['direction'] == 'buy' else c['entry'] - 3 * c['risk']),
                        *bars, hold_left, c.get('cost', 0.0), None)
            if cf is None: return ('unknown', '', actual) if (ctx.now - started) > timedelta(days=2) else (None, '', None)
            what = 'kilid' if d['kind'] == 'lock' else 'erkən çıxış'
            if actual >= cf - 0.05: return 'right', '', actual
            if actual < cf - 0.15: return 'mistake', f'{what}: nəticə {actual:+.2f}R, onsuz {cf:+.2f}R olardı', actual
            return 'neutral', '', actual
        return 'noted', '', actual


# ---------------------------------------------------------------- 2. Market analyst
class Analyst(Agent):
    name = 'analitik'; title = 'Bazar analitiki'; role = 'Hər simvolda bazarın vəziyyəti: sakit / normal / hərəkətli'
    PARAMS = {'calm_pct': (35.0, 20.0, 50.0), 'busy_pct': (70.0, 55.0, 90.0)}
    EVERY = 300

    def run(self, ctx):
        out = []
        for symbol in ctx.focus_symbols():
            frame = ctx.candles(symbol, 'M15', 120)
            if frame is None or len(frame) < 40: continue
            tr = (frame['high'] - frame['low']).rolling(14).mean().dropna()
            if tr.empty: continue
            pct = 100.0 * (tr < tr.iloc[-1]).mean()
            ema = frame['close'].ewm(span=20).mean(); slope = (ema.iloc[-1] - ema.iloc[-5]) / max(tr.iloc[-1], 1e-12)
            state = 'sakit' if pct < self.p('calm_pct') else 'hərəkətli' if pct > self.p('busy_pct') else 'normal'
            trend = 'yuxarı' if slope > 0.3 else 'aşağı' if slope < -0.3 else 'yan'
            self.office.post(self.name, 'market', symbol, {'state': state, 'volatility_pct': round(pct), 'trend': trend})
            out.append(f'{symbol}: {state}, {trend}')
        self.say('working' if out else 'idle', ' · '.join(out) if out else 'Açıq bazar yoxdur')


# ---------------------------------------------------------------- 3. News reporter
class Reporter(Agent):
    name = 'xeber'; title = 'Xəbər müxbiri'; role = 'Gələn xəbərlər və xəbərdən sonrakı isti dövr'
    PARAMS = {}
    EVERY = 120

    def run(self, ctx):
        soon = []
        for e in ctx.news_events():
            t = getattr(e, 'time', None)
            if t is None or str(getattr(e, 'importance', '')).upper() != 'HIGH': continue
            minutes = (t - ctx.now).total_seconds() / 60
            if -30 <= minutes <= 180: soon.append((minutes, f"{getattr(e, 'currency', '')} {getattr(e, 'name', '')}"))
        soon.sort()
        if soon: self.office.post(self.name, 'news', 'next', [{'minutes': round(m), 'title': s} for m, s in soon[:5]])
        self.say('alert' if soon and soon[0][0] <= 30 else 'working',
                 ('; '.join(f'{s} ({m:+.0f} dəq)' for m, s in soon[:3])) if soon else 'Yaxın 3 saatda vacib xəbər yoxdur')


# ---------------------------------------------------------------- 4. Trader
class Trader(Agent):
    name = 'treyder'; title = 'Treyder'; role = 'Strategiyaları işlədir, giriş təklif edir'
    PARAMS = {}

    def run(self, ctx):
        try: diag = json.loads(ctx.status().get('strategy_diagnostics') or '{}')
        except (TypeError, ValueError): diag = {}
        parts = [f"{name}: {', '.join(list(reasons)[:1]) or 'siqnal'}" for name, reasons in diag.items()]
        self.say('working', ' · '.join(parts) if parts else 'Strategiyalar işləyir')

    def observe(self, ctx, symbol, strategy, reason):
        self.office.decide(self.name, 'signal', symbol, 'propose', reason or 'siqnal', {'strategy': strategy})


# ---------------------------------------------------------------- 11. Historian
class Historian(Agent):
    name = 'tarixci'; title = 'Tarixçi'; role = 'Keçmişi daim analiz edir: saat, gün, bazar vəziyyəti'
    PARAMS = {}
    EVERY = 300

    def run(self, ctx):
        table = self.office.latest('history_hour', None)
        if not table: self.say('idle', 'Təlim cədvəli hələ yoxdur (bazar günü hazırlanır)'); return
        hour = ctx.now.hour; parts = []
        for symbol, rows in (table['data'] or {}).items():
            row = rows.get(str(hour)) if isinstance(rows, dict) else None
            if row: parts.append(f"{symbol} saat {hour}: orta hərəkət {row.get('move_atr', 0):.2f} ATR, trend davamı {100 * row.get('follow', 0):.0f}%")
        self.say('working', ' · '.join(parts[:3]) if parts else f'Saat {hour} üçün qeyd yoxdur')


# ---------------------------------------------------------------- 10. Researcher
class Researcher(Agent):
    name = 'tedqiqatci'; title = 'Tədqiqatçı'; role = 'Ayarların variantlarını tarixdə sınayır, yaxşılaşma təklif edir'
    PARAMS = {}
    EVERY = 600

    def run(self, ctx):
        last = self.office.latest('training', None)
        self.say('working' if last else 'idle', (f"Son təlim {last['time'][:16]}: {last['data'].get('summary', '')}"[:280]) if last else 'Təlim hələ işləməyib')


# ---------------------------------------------------------------- 1. Director
class Director(Agent):
    name = 'direktor'; title = 'Direktor'; role = 'İşçiləri koordinasiya edir, kimin işi yaxşı gedir'
    PARAMS = {}
    EVERY = 600

    def run(self, ctx):
        stats = self.office.snapshot(0)['stats']; notes = []
        for agent, s in stats.items():
            right, wrong = int(s.get('rights') or 0), int(s.get('mistakes') or 0)
            if right + wrong >= 10 and wrong / (right + wrong) > 0.5: notes.append(f'{agent}: səhvlər çoxdur ({wrong}/{right + wrong})')
        if notes: self.office.post(self.name, 'director', 'review', notes)
        working = sum(1 for a in self.office.snapshot(0)['agents'] if a['status'] in ('working', 'alert'))
        self.say('alert' if notes else 'working', ('; '.join(notes)) if notes else f'{working} işçi işdədir, səhv nisbəti normaldır')


ROSTER = (Director, Analyst, Reporter, Trader, Judge, Guard, RiskManager, Technician, Accountant, Researcher, Historian)
