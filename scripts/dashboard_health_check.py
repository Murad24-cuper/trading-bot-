"""Check that the web panel answers (PANEL_URL, default http://127.0.0.1:8000). Usage: python scripts/dashboard_health_check.py [url]"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.dashboard.health import check_panel  # noqa: E402


def main() -> int:
    ok, detail = check_panel(sys.argv[1] if len(sys.argv) > 1 else None)
    print(f"{'OK' if ok else 'ERROR'}: {detail}")
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
