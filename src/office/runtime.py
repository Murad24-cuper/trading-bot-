"""Runs the office inside the bot's cycle. Fail-open: any error in an agent is logged once in a while and the
bot carries on exactly as before. Agents that act are throttled by their own cadence (EVERY seconds)."""
from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from pathlib import Path

from .agents import ROSTER
from .core import Office, config_of

log = logging.getLogger(__name__)
ROUTE = (('time machine', 'hakim'), ('hakim', 'hakim'), ('news', 'xeber'), ('xəbər', 'xeber'),
         ('strategy guard', 'direktor'), ('strategiya keşikçisi', 'direktor'))


class Ctx:
    """What agents may see of the running bot."""

    def __init__(self, bot, now: datetime):
        self.bot = bot; self.now = now; self.mt5 = bot.client.mt5; self.executor = bot.executor
        self.root = Path(bot.settings.root); self.data_dir = Path(getattr(bot, '_data_dir', self.root / 'data'))
        self._rows = None; self._status = None

    def status(self) -> dict:
        if self._status is None: self._status = self.bot.db.get_bot_status() or {}
        return self._status

    def open_positions(self):
        if self._rows is None:
            rows = {int(r['ticket']): r for r in self.bot.db.get_open_trades()}
            self._rows = [(p, rows[int(p.ticket)]) for p in self.bot._owned_positions() if int(p.ticket) in rows]
        return self._rows

    def tick(self, symbol): return self.mt5.symbol_info_tick(symbol)
    def symbol_info(self, symbol): return self.mt5.symbol_info(symbol)

    def age_minutes(self, pos) -> float:
        from ..time_utils import mt5_epoch_to_utc
        return (self.now - mt5_epoch_to_utc(pos.time, self.mt5)).total_seconds() / 60

    def hold_minutes(self, row) -> float:
        from ..executor import _plan_minutes
        return float(_plan_minutes(row) or self.bot.settings.config.get('risk', {}).get('max_hold_minutes', 30))

    def notify(self, key: str, text: str):
        try: self.bot._notify(key, text); self.bot._event('INFO', text)
        except Exception: pass

    def last_auto_pause(self) -> dict | None:
        with self.bot.db.connect() as c:
            row = c.execute("SELECT time,message FROM bot_events WHERE level='CRITICAL' AND message LIKE '%STOP=PAUSE%' ORDER BY time DESC LIMIT 1").fetchone()
        return dict(row) if row else None

    def manual_pause_after(self, when: str) -> bool:
        with self.bot.db.connect() as c:
            return c.execute("SELECT 1 FROM commands WHERE command='pause' AND created_at>? LIMIT 1", (when,)).fetchone() is not None

    def closed_trades_since(self, since: datetime) -> list[dict]:
        with self.bot.db.connect() as c:
            return [dict(r) for r in c.execute("SELECT * FROM trades WHERE status='closed' AND close_time>=? AND magic=?",
                                                (since.isoformat(), self.bot.settings.magic_number))]

    def m1_after(self, symbol: str, start: datetime):
        """(high, low, close) one-minute arrays after `start` from data/history, or None."""
        path = self.data_dir / 'history' / f'{symbol}_M1.parquet'
        if not path.is_file(): return None
        from .. import parquet_compat
        frame = parquet_compat.read_parquet(path, columns=['high', 'low', 'close'])
        frame = frame[frame.index > start]
        if frame.empty: return None
        return frame['high'].to_numpy(float), frame['low'].to_numpy(float), frame['close'].to_numpy(float)

    def focus_symbols(self) -> list[str]:
        out = []
        symbols = getattr(getattr(self.bot, 'scanner', None), 'symbols', None)
        for logical in self.bot.settings.config.get('universe', {}).get('focus_symbols', []):
            try: actual = symbols.resolve_alias(str(logical)) if symbols else str(logical)
            except Exception: actual = None
            if actual: out.append(actual)
        return out

    def candles(self, symbol, timeframe, count):
        from .. import market_data
        try: return market_data.get_closed_candles(self.mt5, symbol, timeframe, count)
        except Exception: return None

    def news_events(self): return list(getattr(getattr(self.bot, 'scanner', None), '_news_events', []) or [])


class OfficeRuntime:
    def __init__(self, bot):
        self.bot = bot
        self.office = Office(getattr(bot, '_data_dir', Path(bot.settings.root) / 'data'), bot.settings.config)
        self.agents = {cls.name: cls(self.office) for cls in ROSTER}
        self._last = {}; self._errors = {}; self._seen = {}

    @property
    def enabled(self) -> bool: return bool(config_of(self.bot.settings.config).get('enabled', True))

    def tick(self, now: datetime | None = None):
        if not self.enabled: return
        now = now or datetime.now(timezone.utc); ctx = Ctx(self.bot, now); clock = time.monotonic()
        for name, agent in self.agents.items():
            every = float(getattr(agent, 'EVERY', 0))
            if every and clock - self._last.get(name, -1e9) < every: continue
            self._last[name] = clock
            try: agent.run(ctx)
            except Exception as exc:
                if clock - self._errors.get(name, -1e9) > 600:
                    self._errors[name] = clock; log.warning('Office agent %s failed: %s: %s', name, type(exc).__name__, exc)
                    try: self.office.heartbeat(name, agent.title, agent.role, 'error', f'{type(exc).__name__}: {exc}'[:200])
                    except Exception: pass
        if clock - self._last.get('_trim', -1e9) > 3600:
            self._last['_trim'] = clock
            try: self.office.trim()
            except Exception: pass

    def observe_signal(self, symbol: str, strategy: str, taken: bool, reason: str, stage: str):
        """A signal's fate, routed to the agent that decided it; the same story is written once per 30 minutes."""
        if not self.enabled or taken or not reason: return
        import re
        key = (symbol, strategy, re.sub(r'[-+]?\d+(\.\d+)?', '#', reason)[:80]); clock = time.monotonic()
        if clock - self._seen.get(key, -1e9) < 1800: return
        self._seen[key] = clock
        if len(self._seen) > 5000: self._seen.clear()
        low = reason.lower(); agent = 'texnik' if stage == 'order' else next((a for k, a in ROUTE if k in low), 'risk')
        try:
            target = self.agents.get(agent)
            if hasattr(target, 'observe'): target.observe(None, symbol, strategy, reason)
            else: self.office.decide(agent, 'skip', symbol, 'skip', reason, {'strategy': strategy}, acted=True)
        except Exception as exc:
            log.debug('Office observe failed: %s', exc)
