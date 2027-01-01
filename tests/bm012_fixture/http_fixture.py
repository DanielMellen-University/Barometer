"""A test-only HTTP endpoint; the fixture fixes both interface and request path."""

from http.server import BaseHTTPRequestHandler, HTTPServer
import re
from socketserver import TCPServer
from threading import Thread

from contract import (
    LOOPBACK_HOST,
    MAX_BODY,
    REPORT_PATH,
    InvalidReport,
    decode_report,
    encode_ack,
)
from hub import AuthRejected, HubFull


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        # The fixture never writes request paths, headers, or report data to logs.
        pass

    def _reply(self, status, body=b""):
        self.send_response(status)
        if body:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        self._reply(405)

    def do_POST(self):
        if self.path != REPORT_PATH:
            self._reply(404)
            return
        if self.headers.get_all("Content-Type") != ["application/json"]:
            self._reply(415)
            return
        lengths = self.headers.get_all("Content-Length") or []
        if (
            self.headers.get_all("Transfer-Encoding")
            or len(lengths) != 1 or not re.fullmatch(r"[1-9][0-9]{0,3}", lengths[0])
        ):
            self._reply(400)
            return
        length = int(lengths[0])
        if length > MAX_BODY:
            self._reply(413)
            return
        auth = self.headers.get_all("Authorization") or []
        if len(auth) != 1 or not auth[0].startswith("Bearer "):
            self._reply(403)
            return
        try:
            raw = self.rfile.read(length)
            if len(raw) != length:
                self._reply(400)
                return
            report = decode_report(raw)
            self.server.state.ingest(report, auth[0][len("Bearer "):])
        except AuthRejected:
            self._reply(403)
        except HubFull:
            self._reply(503)
        except InvalidReport:
            self._reply(400)
        except TimeoutError:
            self._reply(408)
        else:
            self._reply(200, encode_ack(report))


class _Server(HTTPServer):
    def server_bind(self):
        # HTTPServer.server_bind normally reverse-resolves the interface name.
        # The fixture never needs a name lookup.
        TCPServer.server_bind(self)
        self.server_name = LOOPBACK_HOST
        self.server_port = self.server_address[1]

    def get_request(self):
        conn, address = super().get_request()
        conn.settimeout(1.0)
        return conn, address


class LoopbackHub:
    """Reserve an IPv4 ephemeral port; optionally delay listening for retry tests."""

    def __init__(self, state):
        self._server = _Server((LOOPBACK_HOST, 0), _Handler, bind_and_activate=False)
        try:
            self._server.state = state
            self._server.server_bind()
        except BaseException:
            self._server.server_close()
            raise
        self.port = self._server.server_port
        self._thread = None

    def start(self):
        if self._thread is not None:
            raise RuntimeError("synthetic hub already listening")
        self._server.server_activate()
        self._thread = Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.02})
        self._thread.start()

    def close(self):
        if self._thread is not None:
            self._server.shutdown()
            self._thread.join(timeout=2)
            if self._thread.is_alive():
                raise RuntimeError("synthetic hub did not stop")
        self._server.server_close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
