import io
import importlib.util
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / f'{name}.py')
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def test_closed_stream_is_not_usable():
    rf = _load('run_forever')
    closed = io.StringIO(); closed.close()
    assert not rf._usable(closed)
    assert not rf._usable(None)
    assert rf._usable(io.StringIO())


def test_logging_to_closed_console_does_not_raise_when_disabled(monkeypatch):
    closed = io.StringIO(); closed.close()
    monkeypatch.setattr(sys, 'stderr', closed)
    monkeypatch.setattr(logging, 'raiseExceptions', False)
    logger = logging.getLogger('test.closed.console'); logger.handlers = [logging.StreamHandler(closed)]
    logger.propagate = False
    logger.info('must not raise')          # used to raise ValueError and kill the supervisor


def test_crash_hook_writes_crash_log_even_with_closed_console(tmp_path, monkeypatch):
    rb = _load('run_bot')
    monkeypatch.setattr(rb, 'project_paths', lambda root: (tmp_path, tmp_path))
    monkeypatch.setattr(rb, 'TelegramNotifier', lambda *a, **k: type('N', (), {'send': lambda *a, **k: None})())
    old_hook = sys.excepthook
    try:
        rb.install_crash_handlers()
        closed = io.StringIO(); closed.close()
        monkeypatch.setattr(sys, 'stderr', closed)
        try: raise ValueError('boom')
        except ValueError: sys.excepthook(*sys.exc_info())
        rb._crash_file.flush()
        assert 'ValueError: boom' in (tmp_path / 'crash.log').read_text(encoding='utf-8')
    finally:
        sys.excepthook = old_hook
        import faulthandler; faulthandler.disable()
        try: rb._crash_file.close()
        except Exception: pass
