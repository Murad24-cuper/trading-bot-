"""Read-only audit of the running bot: why it trades or not, what blocks it, what is in effect, what grows.

    python scripts/audit.py                 # since the bot's last start
    python scripts/audit.py --hours 24

Never writes anything (the database is opened read-only). Prints counts and settings only — no secrets: .env is
never read and only selected config keys are shown."""
from __future__ import annotations
import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try: _s.reconfigure(encoding='utf-8', errors='replace')
    except Exception: pass
import argparse
import json
import os
import re
import sqlite3
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
NOW = datetime.now(timezone.utc)


def norm(t) -> str: return re.sub(r'[-+]?\d+(\.\d+)?', '#', str(t or ''))[:150]


def head(title): print(f'\n=== {title}')


def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument('--hours', type=float, default=None); a = ap.parse_args()
    con = sqlite3.connect(f'file:{DATA / "bot.db"}?mode=ro', uri=True); con.row_factory = sqlite3.Row
    def q(sql, p=()):
        try: return [dict(r) for r in con.execute(sql, p).fetchall()]
        except sqlite3.Error as e: return [{'error': str(e)}]
    # since the last start of the bot process (supervisor event) unless --hours
    since = (NOW - timedelta(hours=a.hours)).isoformat() if a.hours else None
    if not since:
        start = q("SELECT time FROM bot_events WHERE message LIKE '%Bot started%' OR message LIKE '%starting bot%' OR message LIKE '%Supervisor%start%' ORDER BY time DESC LIMIT 1")
        since = start[0]['time'] if start and 'time' in start[0] else (NOW - timedelta(hours=12)).isoformat()
    print(f'now {NOW.isoformat(timespec="seconds")} · since {since}')

    head('files that stop or restart the bot')
    for name in ('STOP', 'STOP.txt', 'data/supervisor.stop', 'data/restart.request', 'data/bot.lock', 'data/supervisor.pid', 'data/crash.log'):
        p = ROOT / name
        if p.exists():
            st = p.stat(); txt = p.read_text(encoding='utf-8', errors='replace')[:200].strip() if st.st_size < 20000 else f'{st.st_size} bytes'
            print(f'  {name}: {datetime.fromtimestamp(st.st_mtime, timezone.utc):%Y-%m-%d %H:%M} UTC · {txt!r}')
    crit = q("SELECT time,message FROM bot_events WHERE level='CRITICAL' ORDER BY time DESC LIMIT 5")
    print('  last CRITICAL:'); [print(f"    {r.get('time')} {str(r.get('message'))[:220]}") for r in crit]

    head('bot status')
    st = (q('SELECT * FROM bot_status WHERE id=1') or [{}])[0]
    for k in ('time', 'cycle', 'status', 'mode', 'account_type', 'mt5_connected', 'trade_allowed', 'last_error', 'scan_groups_open', 'strategy_diagnostics'):
        print(f'  {k}: {str(st.get(k))[:250]}')

    head('settings in effect (selected keys)')
    try:
        import yaml
        cfg = yaml.safe_load((ROOT / 'config.yaml').read_text(encoding='utf-8'))
        strat = cfg.get('strategies', {})
        if isinstance(strat, dict):
            for name, e in strat.items():
                if isinstance(e, dict): print(f"  strategy {name}: enabled={e.get('enabled')} symbols={e.get('symbols')} groups={e.get('groups')}")
        elif isinstance(strat, list):
            for e in strat: print(f"  strategy {e.get('name')}: enabled={e.get('enabled')} symbols={e.get('symbols')}")
        for sec in ('live', 'risk', 'demo_risk', 'time_machine', 'hakim', 'demo_exploration', 'news', 'cost_model', 'weekend', 'scanner', 'strategy_guard', 'health'):
            v = cfg.get(sec)
            if isinstance(v, dict): v = {k: x for k, x in v.items() if not isinstance(x, (dict, list)) or k in ('symbols', 'groups', 'strategies')}
            print(f'  {sec}: {json.dumps(v, ensure_ascii=False, default=str)[:600]}')
    except Exception as e: print('  config not readable:', e)

    head('the funnel since')
    rows = q('SELECT * FROM scan_funnel WHERE time>=? ORDER BY time', (since,))
    if rows and 'error' not in rows[0]:
        print(f"  cycles {len(rows)} · {rows[0]['time']} → {rows[-1]['time']}")
        for f in ('symbols_scanned', 'filters_passed', 'signals', 'passed_risk', 'orders'): print(f'  {f}: {sum(int(r[f] or 0) for r in rows)}')
        for field in ('filter_rejections', 'signal_rejections', 'risk_rejections', 'order_rejections'):
            c = Counter()
            for r in rows:
                try: d = json.loads(r[field] or '{}')
                except ValueError: continue
                for k, v in d.items():
                    if isinstance(v, dict): c.update({norm(kk): int(vv or 0) for kk, vv in v.items()})
                    else:
                        try: c[norm(k)] += int(v)
                        except (TypeError, ValueError): pass
            print(f'  -- {field}:'); [print(f'     {v:6d}  {k}') for k, v in c.most_common(8)]
    else: print(' ', rows[:1])

    head('signals since: where they stopped')
    c = Counter((r['strategy'], r['symbol'], norm(r['skip_reason']) if not r['taken'] else 'OPENED') for r in q('SELECT strategy,symbol,taken,skip_reason FROM signals WHERE time>=?', (since,)) if 'error' not in r)
    for (s1, s2, why), v in c.most_common(20): print(f'  {v:6d}  {s1} {s2}: {why}')

    head('signals by hour (UTC): count · opened · main reason')
    by = {}
    for r in q('SELECT time,taken,skip_reason FROM signals WHERE time>=? ORDER BY time', (since,)):
        if 'error' in r: break
        h = str(r['time'])[:13]; b = by.setdefault(h, [0, 0, Counter()]); b[0] += 1
        if r['taken']: b[1] += 1
        else: b[2][norm(r['skip_reason'])[:70]] += 1
    for h, (n, o, why) in by.items(): print(f'  {h}  {n:4d} · {o} · ' + ' | '.join(f'{k} {v}' for k, v in why.most_common(2)))
    tmh = Counter(); p = DATA / 'simulations.jsonl'
    if p.is_file():
        with p.open(encoding='utf-8', errors='replace') as fh:
            for line in fh:
                try: r = json.loads(line)
                except ValueError: continue
                if r.get('source') == 'bot' and str(r.get('time', '')) >= since: tmh[(str(r.get('time'))[:13], r.get('action'))] += 1
    print('  time machine by hour:', ' '.join(f'{h[8:10]}/{h[11:13]}h:{a}={v}' for (h, a), v in sorted(tmh.items())))
    hp = DATA / 'hakim.jsonl'
    print('  hakim.jsonl:', f'{hp.stat().st_size} bytes, changed {datetime.fromtimestamp(hp.stat().st_mtime, timezone.utc):%Y-%m-%d %H:%M} UTC' if hp.is_file() else 'missing')
    for f in ('src/hakim.py', 'src/bot.py', 'src/time_machine_live.py', 'src/history.py'):
        fp = ROOT / f
        print(f'  {f}: changed {datetime.fromtimestamp(fp.stat().st_mtime, timezone.utc):%Y-%m-%d %H:%M} UTC' if fp.is_file() else f'  {f}: MISSING')

    head('time machine and Hakim since')
    acts, reasons = Counter(), Counter()
    p = DATA / 'simulations.jsonl'
    if p.is_file():
        with p.open(encoding='utf-8', errors='replace') as fh:
            for line in fh:
                try: r = json.loads(line)
                except ValueError: continue
                if r.get('source') == 'bot' and str(r.get('time', '')) >= since: acts[r.get('action')] += 1; reasons[norm(r.get('reason'))] += 1
    print('  time machine:', dict(acts)); [print(f'     {v:5d} {k}') for k, v in reasons.most_common(5)]
    hk, hr, n = Counter(), Counter(), 0
    p = DATA / 'hakim.jsonl'
    if p.is_file():
        with p.open(encoding='utf-8', errors='replace') as fh:
            for line in fh:
                try: r = json.loads(line)
                except ValueError: continue
                if str(r.get('time', '')) < since: continue
                n += 1; hk[((r.get('hakim') or {}).get('action'), r.get('agree'), r.get('shadow'))] += 1; hr[norm((r.get('hakim') or {}).get('reason'))] += 1
    print(f'  hakim lines: {n} · (action, agrees with time machine, shadow): {dict(hk)}'); [print(f'     {v:5d} {k}') for k, v in hr.most_common(5)]

    head('trades')
    for r in q('SELECT ticket,symbol,strategy,direction,status,open_time,close_time,close_reason,round(profit,2) profit FROM trades ORDER BY open_time DESC LIMIT 8'): print(' ', r)

    head('warnings/errors since (grouped)')
    ev = Counter((r['level'], r['source'], norm(r['message'])) for r in q("SELECT level,source,message FROM bot_events WHERE time>=? AND level IN ('WARNING','ERROR','CRITICAL')", (since,)) if 'error' not in r)
    for (lvl, src, m), v in ev.most_common(20): print(f'  {v:6d} {lvl:8s} {src}: {m}')

    head('blocks')
    print('  adaptive_gates:', q('SELECT scope,name,disabled_until,reason FROM adaptive_gates WHERE disabled_until>?', (NOW.isoformat(),)))
    print('  strategy_guard:', q('SELECT strategy,symbol,state,weight,trades,round(live_r,3) live_r,paused_until FROM strategy_guard'))
    print('  weekly_limits:', q('SELECT * FROM weekly_limits ORDER BY week_start DESC LIMIT 1'))
    print('  daily_stats:', q('SELECT date,pnl,trades_count FROM daily_stats ORDER BY date DESC LIMIT 3'))
    print('  commands since:', q('SELECT command,status,message,created_at FROM commands WHERE created_at>=? ORDER BY created_at DESC LIMIT 10', (since,)))

    head('what grows (largest under data/ and logs/)')
    sizes = []
    for base in (DATA, ROOT / 'logs', ROOT / 'reports', ROOT / 'backups'):
        if not base.exists(): continue
        for dp, _, fs in os.walk(base):
            for f in fs:
                try: sizes.append((os.path.getsize(os.path.join(dp, f)), os.path.relpath(os.path.join(dp, f), ROOT)))
                except OSError: pass
    for s, pth in sorted(sizes, reverse=True)[:15]: print(f'  {s / 1e6:9.1f} MB  {pth}')
    tot = Counter()
    for s, pth in sizes: tot[pth.split(os.sep)[0] + '/' + (pth.split(os.sep)[1] if os.sep in pth else '')] += s
    print('  totals:', {k: f'{v / 1e9:.2f} GB' for k, v in tot.most_common(8)})
    hist = DATA / 'history'
    if hist.is_dir():
        syms = Counter(p.name.split('_')[0] for p in hist.glob('*.parquet'))
        print(f'  data/history symbols ({len(syms)}):', ', '.join(sorted(syms)))
    for name in ('bot_stdout.log', 'crash.log'):
        for p in (DATA / name, ROOT / 'logs' / name):
            if p.is_file():
                tail = p.read_text(encoding='utf-8', errors='replace').splitlines()[-8:]
                print(f'  tail {p.relative_to(ROOT)}:'); [print('    ' + t[:200]) for t in tail]
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
