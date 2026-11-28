import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from src.dashboard.health import check_panel


def _serve(body):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.send_header('Content-Type', 'application/json'); self.end_headers(); self.wfile.write(body)
        def log_message(self, *a): pass
    server = HTTPServer(('127.0.0.1', 0), H); threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def test_panel_health_ok_and_wrong_answer():
    good = _serve(json.dumps({'authenticated': False}).encode())
    bad = _serve(b'[]')
    try:
        assert check_panel(f'http://127.0.0.1:{good.server_port}')[0]
        assert not check_panel(f'http://127.0.0.1:{bad.server_port}')[0]
    finally:
        good.shutdown(); bad.shutdown()


def test_panel_health_when_nothing_listens():
    ok, detail = check_panel('http://127.0.0.1:9', timeout=1)
    assert not ok and 'cavab vermir' in detail
