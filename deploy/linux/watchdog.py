#!/usr/bin/env python3
"""Hang watchdog for the server (runs on the host every minute from a systemd timer).

The bot writes a heartbeat to data/bot.db every few seconds. If the bot says it is running but
the heartbeat is older than HANG_SECONDS, the whole MT5 container is restarted (this also
recovers a frozen MT5 terminal, which the in-container supervisor cannot). Guards: the
container must have been up for a while, and restarts are at least COOLDOWN apart.
State goes to data/watchdog.json (shown in the panel), an event to the bot's log table,
and a Telegram message when the token is in .env. Standard library only.
"""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
import json
import sqlite3
import subprocess
import urllib.parse
import urllib.request

ROOT = Path('/opt/tradingbot')
DB = ROOT / 'data' / 'bot.db'
STATE = ROOT / 'data' / 'watchdog.json'
CONTAINER = 'tradingbot-mt5'
HANG_SECONDS = 300
MIN_UPTIME = 600
COOLDOWN = 900
# After a container (re)start MT5 under Wine can take 10+ minutes before the bot writes its first
# heartbeat. While the heartbeat is still from before the start, wait this long instead of
# MIN_UPTIME; otherwise every restart is killed before the bot is up and the loop never ends.
STARTUP_GRACE = 2400
CONTAINER_STARTED: datetime | None = None


def now() -> datetime: return datetime.now(timezone.utc)


def parse(value) -> datetime | None:
    try:
        stamp = datetime.fromisoformat(str(value).replace('Z', '+00:00')[:32])
        return stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError): return None


def heartbeat() -> tuple[str | None, float | None]:
    with sqlite3.connect(f'file:{DB}?mode=ro', uri=True, timeout=10) as c:
        row = c.execute('SELECT status,time FROM bot_status WHERE id=1').fetchone()
    if not row: return None, None
    stamp = parse(row[1])
    return row[0], ((now() - stamp).total_seconds() if stamp else None)


def uptime() -> float | None:
    out = subprocess.run(['docker', 'inspect', '-f', '{{.State.Running}} {{.State.StartedAt}}', CONTAINER], capture_output=True, text=True, timeout=30)
    if out.returncode != 0: return None
    running, started = (out.stdout.strip().split(' ', 1) + [''])[:2]
    stamp = parse(started[:26] + '+00:00') if started else None
    global CONTAINER_STARTED
    CONTAINER_STARTED = stamp if running == 'true' else None
    return (now() - stamp).total_seconds() if running == 'true' and stamp else None


def telegram(text: str) -> None:
    env = {}
    try:
        for line in (ROOT / '.env').read_text(encoding='utf-8').splitlines():
            if '=' in line and not line.lstrip().startswith('#'):
                key, value = line.split('=', 1); env[key.strip()] = value.strip().strip('"').strip("'")
    except OSError: return
    token, chat = env.get('TELEGRAM_BOT_TOKEN'), env.get('TELEGRAM_CHAT_ID')
    if not token or not chat: return
    data = urllib.parse.urlencode({'chat_id': chat, 'text': text}).encode()
    try: urllib.request.urlopen(f'https://api.telegram.org/bot{token}/sendMessage', data=data, timeout=15).read()
    except OSError: pass


def log_event(message: str) -> None:
    try:
        with sqlite3.connect(DB, timeout=10) as c:
            c.execute('INSERT INTO bot_events(time,level,source,message) VALUES (?,?,?,?)', (now().isoformat(), 'WARNING', 'watchdog', message))
    except sqlite3.Error: pass


AUTO_STOP_REASONS = ('signal ', 'existing bot lock')   # written by a process kill, not by the user


def clear_automatic_stop(data: Path, container_started: datetime | None) -> list[str]:
    """Remove stop/lock files that a container restart left behind.

    A restart sends SIGTERM, the bot then writes supervisor.stop ("signal SIGTERM") and the new
    container never starts the bot again. A bot.lock from before the container start points to a
    process that no longer exists (Wine reuses small PIDs, so it can look alive). User stops
    (dashboard stop, HALT, weekly drawdown stop) are never touched.
    """
    removed = []
    if container_started is None:
        return removed
    started = container_started.timestamp()
    stop = data / 'supervisor.stop'
    try:
        reason = stop.read_text(encoding='utf-8').strip()
        if stop.stat().st_mtime < started and reason.startswith(AUTO_STOP_REASONS):
            stop.unlink(); removed.append(f'supervisor.stop ({reason})')
    except OSError:
        pass
    for name in ('bot.lock', 'supervisor.pid'):
        lock = data / name
        try:
            if lock.stat().st_mtime < started and not (data / 'supervisor.stop').exists():
                lock.unlink(); removed.append(name)
        except OSError:
            pass
    return removed


def should_restart(status, age, up, since_last_restart) -> bool:
    """Restart only a bot that was up after this container start and then stopped beating."""
    if status != 'running' or age is None or up is None or age <= HANG_SECONDS:
        return False
    if since_last_restart is not None and since_last_restart < COOLDOWN:
        return False
    not_started_yet = age >= up          # last heartbeat is older than the container itself
    return up > (STARTUP_GRACE if not_started_yet else MIN_UPTIME)


def main() -> int:
    state = {}
    try: state = json.loads(STATE.read_text(encoding='utf-8'))
    except (OSError, ValueError): pass
    state.update(checked_at=now().isoformat(), last_error='')
    try:
        status, age = heartbeat(); up = uptime()
        state.update(bot_status=status, heartbeat_age=age, container_uptime=up)
        removed = clear_automatic_stop(ROOT / 'data', CONTAINER_STARTED)
        if removed:
            state['cleared'] = {'at': now().isoformat(), 'files': removed}
            log_event('Watchdog removed files left by a container restart: ' + ', '.join(removed))
        last = parse(state.get('last_restart'))
        if should_restart(status, age, up, (now() - last).total_seconds() if last else None):
            minutes = int(age // 60)
            log_event(f'Hang watchdog: no heartbeat for {minutes} min; restarting the MT5 container')
            result = subprocess.run(['docker', 'restart', CONTAINER], capture_output=True, text=True, timeout=180)
            state.update(last_restart=now().isoformat(), restarts=int(state.get('restarts', 0)) + 1,
                         last_restart_ok=result.returncode == 0)
            telegram(f'⚠️ Bot {minutes} dəqiqə cavab vermədi. İlişmə keşikçisi onu yenidən başlatdı'
                     + ('.' if result.returncode == 0 else f', amma alınmadı: {result.stderr.strip()[:200]}'))
    except Exception as exc:                                  # never crash the timer; show it in the panel
        state['last_error'] = str(exc)[:300]
    tmp = STATE.with_suffix('.tmp'); tmp.write_text(json.dumps(state, indent=1), encoding='utf-8'); tmp.replace(STATE)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
