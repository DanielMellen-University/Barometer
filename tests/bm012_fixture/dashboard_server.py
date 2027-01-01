"""Serve only allowlisted, redacted BM012 fixtures on an ephemeral loopback port."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import json
from socketserver import TCPServer
from threading import Thread

from contract import LOOPBACK_HOST
from dashboard_scenarios import SCENARIOS, dashboard_scenario


API_PATH = "/fixture/snapshot"
MAX_RESPONSE = 24 * 1024
ASSET_ROOT = Path(__file__).resolve().parents[2] / "dashboard" / "fixture-machines"
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    **{f"/{name}.mjs": (f"{name}.mjs", "text/javascript; charset=utf-8") for name in (
        "app", "chart", "panels", "readings", "request", "snapshot", "status", "timeline",
    )},
}


class FixtureHandler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, status, body=b"", content_type="text/plain; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; "
                         "base-uri 'none'; frame-ancestors 'self'")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Connection", "close")
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        expected_host = f"{LOOPBACK_HOST}:{self.server.server_port}"
        if self.headers.get_all("Host") != [expected_host]:
            self.reply(403)
            return
        path, marker, query = self.path.partition("?")
        if path in ASSETS and not marker:
            name, content_type = ASSETS[path]
            self.reply(200, (ASSET_ROOT / name).read_bytes(), content_type)
            return
        if path != API_PATH:
            self.reply(404)
            return
        scenario = query.removeprefix("scenario=") if marker else "comparison"
        if marker and (scenario not in SCENARIOS or query != f"scenario={scenario}"):
            self.reply(400)
            return
        data = self.server.snapshot_for(scenario)
        if data is None:
            self.reply(503)
            return
        body = json.dumps(data, separators=(",", ":"), allow_nan=False).encode("ascii")
        if len(body) > MAX_RESPONSE:
            self.reply(503)
            return
        self.reply(200, body, "application/json")

    def do_POST(self):
        self.reply(405)


class FixtureServer(HTTPServer):
    def server_bind(self):
        TCPServer.server_bind(self)
        self.server_name = LOOPBACK_HOST
        self.server_port = self.server_address[1]

    def get_request(self):
        conn, address = super().get_request()
        conn.settimeout(2)
        return conn, address


@contextmanager
def fixture_dashboard(snapshot_for=dashboard_scenario):
    with FixtureServer((LOOPBACK_HOST, 0), FixtureHandler) as server:
        server.snapshot_for = snapshot_for
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join(timeout=3)
            if thread.is_alive():
                raise RuntimeError("dashboard fixture server did not stop")
