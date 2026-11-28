"""Health check for the web panel (src/panel, FastAPI): it answers /api/session over HTTP.

The panel runs in its own container (tradingbot-dashboard, port 8000). PANEL_URL overrides the address."""
from __future__ import annotations

import json
import os
import urllib.request

DEFAULT_URL = 'http://127.0.0.1:8000'


def panel_url() -> str:
    return (os.getenv('PANEL_URL') or DEFAULT_URL).rstrip('/')


def check_panel(url: str | None = None, timeout: float = 5.0) -> tuple[bool, str]:
    """True when the panel answers /api/session with JSON."""
    base = (url or panel_url()).rstrip('/')
    try:
        with urllib.request.urlopen(f'{base}/api/session', timeout=timeout) as response:
            body = json.loads(response.read().decode('utf-8'))
    except Exception as exc:
        return False, f'Panel cavab vermir ({base}): {type(exc).__name__}: {exc}'
    if not isinstance(body, dict) or 'authenticated' not in body:
        return False, f'Panel gözlənilməyən cavab verdi ({base})'
    return True, f'Panel işləyir ({base})'
