import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location('watchdog', Path(__file__).resolve().parents[1] / 'deploy' / 'linux' / 'watchdog.py')
wd = importlib.util.module_from_spec(spec); spec.loader.exec_module(wd)


def test_fresh_container_with_old_heartbeat_gets_startup_grace():
    # Heartbeat from 2 days ago, container up 12 min: the bot is still starting -> no restart.
    assert not wd.should_restart('running', 2 * 86400, 720, None)
    # After the grace it is really stuck.
    assert wd.should_restart('running', 2 * 86400, wd.STARTUP_GRACE + 60, None)


def test_bot_that_was_up_and_then_hung_is_restarted_after_min_uptime():
    assert wd.should_restart('running', 400, 3600, None)
    assert not wd.should_restart('running', 200, 3600, None)          # heartbeat fresh enough
    assert not wd.should_restart('running', 400, 3600, 300)           # cooldown
    assert not wd.should_restart('stopped', 4000, 3600, None)


def test_automatic_stop_files_from_before_the_restart_are_cleared(tmp_path):
    import os
    from datetime import datetime, timezone, timedelta
    started = datetime.now(timezone.utc)
    old = (started - timedelta(hours=1)).timestamp()
    (tmp_path / 'supervisor.stop').write_text('signal SIGTERM\n', encoding='utf-8')
    (tmp_path / 'bot.lock').write_text('1416 x\n', encoding='utf-8')
    for name in ('supervisor.stop', 'bot.lock'):
        os.utime(tmp_path / name, (old, old))
    removed = wd.clear_automatic_stop(tmp_path, started)
    assert not (tmp_path / 'supervisor.stop').exists() and not (tmp_path / 'bot.lock').exists()
    assert len(removed) == 2


def test_user_stop_and_fresh_files_are_kept(tmp_path):
    import os
    from datetime import datetime, timezone, timedelta
    started = datetime.now(timezone.utc)
    old = (started - timedelta(hours=1)).timestamp()
    stop = tmp_path / 'supervisor.stop'; stop.write_text('dashboard stop command\n', encoding='utf-8'); os.utime(stop, (old, old))
    lock = tmp_path / 'bot.lock'; lock.write_text('1416 x\n', encoding='utf-8'); os.utime(lock, (old, old))
    assert wd.clear_automatic_stop(tmp_path, started) == []      # user stop: nothing touched
    stop.unlink()
    fresh = tmp_path / 'bot.lock'; fresh.write_text('7 x\n', encoding='utf-8')  # written after the start
    assert wd.clear_automatic_stop(tmp_path, started - timedelta(minutes=5)) == []
