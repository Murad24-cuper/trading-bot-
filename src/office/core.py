"""The office: a shared board, a decision journal, a mistake book and bounded settings for the bot's agents.

Everything lives in data/office.db (separate from bot.db so the office can never lock the trading database).
An agent may only act when office.enabled is on and its own office.act.<name> switch is on; every action
and every piece of advice is written to the journal with its reason, and is graded later by the Accountant.
Settings an agent learns are clamped to bounds fixed in code: no agent can widen them, and none of them
touches risk per trade or the loss limits (those belong to the Risk manager and are not learnable)."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA = '''
CREATE TABLE IF NOT EXISTS agents(name TEXT PRIMARY KEY, title TEXT, role TEXT, status TEXT, say TEXT, acts INTEGER, updated_at TEXT);
CREATE TABLE IF NOT EXISTS board(id INTEGER PRIMARY KEY, time TEXT, agent TEXT, topic TEXT, subject TEXT, data TEXT);
CREATE INDEX IF NOT EXISTS board_topic ON board(topic, subject, id);
CREATE TABLE IF NOT EXISTS decisions(id INTEGER PRIMARY KEY, time TEXT, agent TEXT, kind TEXT, subject TEXT, ticket INTEGER,
  action TEXT, reason TEXT, context TEXT, acted INTEGER, outcome_r REAL, verdict TEXT, mistake TEXT, resolved_at TEXT);
CREATE INDEX IF NOT EXISTS decisions_ticket ON decisions(ticket);
CREATE INDEX IF NOT EXISTS decisions_agent ON decisions(agent, id);
CREATE TABLE IF NOT EXISTS params(agent TEXT, key TEXT, value REAL, low REAL, high REAL, reason TEXT, updated_at TEXT, PRIMARY KEY(agent, key));
CREATE TABLE IF NOT EXISTS param_history(id INTEGER PRIMARY KEY, time TEXT, agent TEXT, key TEXT, old REAL, new REAL, reason TEXT);
CREATE TABLE IF NOT EXISTS switches(agent TEXT PRIMARY KEY, act INTEGER, updated_at TEXT);
'''
ACTING = ('muhafizeci', 'texnik')   # agents that can act themselves; Hakim and the Risk manager act through the bot
DEFAULTS = {'enabled': True, 'act': {'muhafizeci': True, 'texnik': True}, 'board_keep': 20000, 'decisions_keep': 50000}


def now_iso() -> str: return datetime.now(timezone.utc).isoformat()


def config_of(config: dict) -> dict:
    raw = (config or {}).get('office') or {}
    out = {**DEFAULTS, **raw}; out['act'] = {**DEFAULTS['act'], **(raw.get('act') or {})}
    return out


class Office:
    def __init__(self, data_dir: str | Path, config: dict | None = None):
        self.path = Path(data_dir) / 'office.db'; self.path.parent.mkdir(parents=True, exist_ok=True)
        self.config = config_of(config or {}); self._lock = threading.Lock()
        with self.connect() as c: c.executescript(SCHEMA)

    def connect(self):
        c = sqlite3.connect(self.path, timeout=5); c.row_factory = sqlite3.Row
        c.execute('PRAGMA journal_mode=WAL'); c.execute('PRAGMA busy_timeout=5000')
        return c

    def can_act(self, agent: str) -> bool:
        """office.enabled and the agent's switch: the panel's switch (office.db) wins over config.yaml office.act."""
        if not self.config.get('enabled', True) or agent not in ACTING: return False
        try:
            with self.connect() as c: row = c.execute('SELECT act FROM switches WHERE agent=?', (agent,)).fetchone()
        except sqlite3.Error: row = None
        return bool(row['act']) if row else bool(self.config['act'].get(agent, False))

    def set_switch(self, agent: str, act: bool):
        if agent not in ACTING: raise ValueError(f'{agent} cannot act')
        with self._lock, self.connect() as c:
            c.execute('INSERT INTO switches(agent,act,updated_at) VALUES (?,?,?) ON CONFLICT(agent) DO UPDATE SET act=excluded.act,updated_at=excluded.updated_at',
                      (agent, int(bool(act)), now_iso()))

    # ---- agents ----
    def heartbeat(self, agent: str, title: str, role: str, status: str, say: str):
        with self._lock, self.connect() as c:
            c.execute('INSERT INTO agents(name,title,role,status,say,acts,updated_at) VALUES (?,?,?,?,?,?,?) '
                      'ON CONFLICT(name) DO UPDATE SET title=excluded.title,role=excluded.role,status=excluded.status,say=excluded.say,acts=excluded.acts,updated_at=excluded.updated_at',
                      (agent, title, role, status, str(say)[:300], int(self.can_act(agent)), now_iso()))

    # ---- board ----
    def post(self, agent: str, topic: str, subject: str, data: Any):
        with self._lock, self.connect() as c:
            c.execute('INSERT INTO board(time,agent,topic,subject,data) VALUES (?,?,?,?,?)',
                      (now_iso(), agent, topic, str(subject), json.dumps(data, ensure_ascii=False, default=str)))

    def latest(self, topic: str, subject: str | None = None) -> dict | None:
        q = 'SELECT * FROM board WHERE topic=?' + (' AND subject=?' if subject is not None else '') + ' ORDER BY id DESC LIMIT 1'
        with self.connect() as c:
            row = c.execute(q, (topic,) + ((str(subject),) if subject is not None else ())).fetchone()
        if not row: return None
        out = dict(row); out['data'] = json.loads(out['data'] or 'null'); return out

    # ---- journal ----
    def decide(self, agent: str, kind: str, subject: str, action: str, reason: str, context: dict | None = None,
               acted: bool = False, ticket: int | None = None) -> int:
        with self._lock, self.connect() as c:
            cur = c.execute('INSERT INTO decisions(time,agent,kind,subject,ticket,action,reason,context,acted) VALUES (?,?,?,?,?,?,?,?,?)',
                            (now_iso(), agent, kind, str(subject), ticket, action, str(reason)[:500],
                             json.dumps(context or {}, ensure_ascii=False, default=str), int(bool(acted))))
            return int(cur.lastrowid)

    def has_decision(self, agent: str, kind: str, ticket: int) -> bool:
        with self.connect() as c:
            return c.execute('SELECT 1 FROM decisions WHERE agent=? AND kind=? AND ticket=? LIMIT 1', (agent, kind, int(ticket))).fetchone() is not None

    def unresolved(self, ticket: int) -> list[dict]:
        with self.connect() as c:
            return [dict(r) for r in c.execute('SELECT * FROM decisions WHERE ticket=? AND resolved_at IS NULL', (int(ticket),))]

    def resolve(self, decision_id: int, outcome_r: float | None, verdict: str, mistake: str = ''):
        with self._lock, self.connect() as c:
            c.execute('UPDATE decisions SET outcome_r=?,verdict=?,mistake=?,resolved_at=? WHERE id=?',
                      (outcome_r, verdict, mistake or None, now_iso(), int(decision_id)))

    def recent(self, limit: int = 50, agent: str | None = None) -> list[dict]:
        q = 'SELECT * FROM decisions' + (' WHERE agent=?' if agent else '') + ' ORDER BY id DESC LIMIT ?'
        with self.connect() as c:
            return [dict(r) for r in c.execute(q, ((agent,) if agent else ()) + (int(limit),))]

    # ---- bounded settings ----
    def param(self, agent: str, key: str, default: float, low: float, high: float) -> float:
        with self.connect() as c:
            row = c.execute('SELECT value FROM params WHERE agent=? AND key=?', (agent, key)).fetchone()
        value = float(row['value']) if row else float(default)
        return min(max(value, float(low)), float(high))

    def set_param(self, agent: str, key: str, value: float, low: float, high: float, reason: str) -> float:
        new = min(max(float(value), float(low)), float(high))
        with self._lock, self.connect() as c:
            row = c.execute('SELECT value FROM params WHERE agent=? AND key=?', (agent, key)).fetchone()
            old = float(row['value']) if row else None
            c.execute('INSERT INTO params(agent,key,value,low,high,reason,updated_at) VALUES (?,?,?,?,?,?,?) '
                      'ON CONFLICT(agent,key) DO UPDATE SET value=excluded.value,low=excluded.low,high=excluded.high,reason=excluded.reason,updated_at=excluded.updated_at',
                      (agent, key, new, float(low), float(high), reason, now_iso()))
            if old is None or abs(old - new) > 1e-12:
                c.execute('INSERT INTO param_history(time,agent,key,old,new,reason) VALUES (?,?,?,?,?,?)', (now_iso(), agent, key, old, new, reason))
        return new

    def trim(self):
        with self._lock, self.connect() as c:
            c.execute('DELETE FROM board WHERE id <= (SELECT max(id) FROM board) - ?', (int(self.config['board_keep']),))
            c.execute('DELETE FROM decisions WHERE resolved_at IS NOT NULL AND id <= (SELECT max(id) FROM decisions) - ?', (int(self.config['decisions_keep']),))

    def snapshot(self, decisions: int = 60) -> dict:
        with self.connect() as c:
            agents = [dict(r) for r in c.execute('SELECT * FROM agents')]
            params = [dict(r) for r in c.execute('SELECT * FROM params ORDER BY agent,key')]
            history = [dict(r) for r in c.execute('SELECT * FROM param_history ORDER BY id DESC LIMIT 40')]
            board = [dict(r) for r in c.execute('SELECT id,time,agent,topic,subject,substr(data,1,400) data FROM board ORDER BY id DESC LIMIT 30')]
            stats = {r['agent']: dict(r) for r in c.execute(
                "SELECT agent, count(*) n, sum(acted) acted, sum(verdict='mistake') mistakes, sum(verdict='right') rights, "
                "avg(outcome_r) avg_r FROM decisions GROUP BY agent")}
            today = datetime.now(timezone.utc).date().isoformat()
            day = dict(c.execute("SELECT sum(acted AND agent IN ('muhafizeci','texnik')) acted, sum(verdict='mistake') mistakes FROM decisions WHERE time>=?", (today,)).fetchone())
        return {'agents': agents, 'decisions': self.recent(decisions), 'params': params, 'param_history': history,
                'board': board, 'stats': stats, 'enabled': bool(self.config.get('enabled', True)),
                'act': {a: self.can_act(a) for a in ACTING}, 'today': {k: int(v or 0) for k, v in day.items()}}


class Agent:
    """Base for every office worker. PARAMS: key -> (default, low, high); bounds are fixed here."""
    name = 'agent'; title = 'Agent'; role = ''
    PARAMS: dict[str, tuple[float, float, float]] = {}

    def __init__(self, office: Office):
        self.office = office

    def p(self, key: str) -> float:
        default, low, high = self.PARAMS[key]
        return self.office.param(self.name, key, default, low, high)

    def learn(self, key: str, value: float, reason: str) -> float:
        default, low, high = self.PARAMS[key]
        return self.office.set_param(self.name, key, value, low, high, reason)

    def say(self, status: str, text: str):
        self.office.heartbeat(self.name, self.title, self.role, status, text)

    def can_act(self) -> bool: return self.office.can_act(self.name)
