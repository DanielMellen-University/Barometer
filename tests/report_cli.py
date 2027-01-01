#!/usr/bin/env python3
"""Exercise the built Barometer roles, using only generated data and loopback."""

from contextlib import contextmanager
import http.client
import http.server
import json
import os
from pathlib import Path
import re
import selectors
import socket
from socketserver import TCPServer
import subprocess
import sys
import tempfile
import threading
from unittest.mock import patch

HOST = "127.0.0.1"
REPORT = "/api/report/v1"
CONTENT_TYPE = "text/tab-separated-values"
TOKEN_A = "synthetic-token_0201"
TOKEN_B = "synthetic-token_0202"
WEAK = "sample-weak"
HEALTHY = "sample-healthy"


def config(path, *lines):
    path.write_text("\n".join(("router=none", "interval_seconds=1", *lines)) + "\n",
                    encoding="ascii")
    return path


def wifi(path, quality, signal):
    path.write_text((
        "Inter-| sta-|   Quality        |   Discarded packets               | Missed | WE\n"
        " face | tus | link level noise | nwid crypt frag retry misc | beacon | 22\n"
        f"fixture0: 0000 {quality}. {signal}. -95. 0 0 0 0 0 0\n"
    ), encoding="ascii")
    return path


def hub_config(path):
    return config(path, "report_role=hub", f"report_peers={WEAK}:{TOKEN_A},{HEALTHY}:{TOKEN_B}")


def reporter_config(path, name, token, port):
    return config(path, "report_role=reporter", f"report_machine={name}",
                  f"report_address={HOST}", f"report_port={port}", f"report_token={token}")


def run(exe, env, *args, expect=0):
    p = subprocess.run([exe, *map(str, args)], env=env, capture_output=True,
                       text=True, timeout=15, check=False)
    assert p.returncode == expect, (args, p.returncode, p.stdout, p.stderr)
    assert TOKEN_A not in p.stdout + p.stderr and TOKEN_B not in p.stdout + p.stderr
    return p


@contextmanager
def dashboard(exe, env, conf, data):
    args = [exe, "dashboard", "--ephemeral", "--config", str(conf), "--data-dir", str(data)]
    proc = subprocess.Popen(args, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(proc.stdout, selectors.EVENT_READ)
            assert selector.select(10), "native dashboard did not print its listener"
            line = proc.stdout.readline()
        match = re.fullmatch(r"Dashboard listening on http://127\.0\.0\.1:(\d+)/\n", line)
        assert match, (proc.poll(), line, proc.stderr.read() if proc.poll() is not None else "")
        port = int(match[1])
        assert 0 < port <= 65535
        yield port
    finally:
        if proc.poll() is None:
            proc.terminate()
        try:
            out, err = proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, err = proc.communicate()
        assert proc.returncode == 0, (proc.returncode, out, err)
        assert TOKEN_A not in out + err and TOKEN_B not in out + err


def request(port, method, path, *, token=None, text="", duplicate=False):
    c = http.client.HTTPConnection(HOST, port, timeout=4)
    try:
        c.putrequest(method, path)
        if text:
            c.putheader("Content-Type", CONTENT_TYPE)
            c.putheader("Content-Length", str(len(text.encode("ascii"))))
        if token:
            c.putheader("Authorization", "Bearer " + token)
        if duplicate:
            c.putheader("authorization", "Bearer " + token)
        c.endheaders(text.encode("ascii"))
        result = c.getresponse()
        body = result.read().decode("utf-8")
        assert TOKEN_A not in body and TOKEN_B not in body
        return result.status, body, dict(result.getheaders())
    finally:
        c.close()


def machines(port):
    status, body, _ = request(port, "GET", "/api/machines")
    assert status == 200, (status, body)
    payload = json.loads(body)
    assert payload["version"] == 1
    return {m["id"]: m for m in payload["machines"]}


def local_rows(data):
    return [line for leaf in sorted(data.glob("raw-*.tsv"))
            for line in leaf.read_text(encoding="ascii").splitlines()[1:]]


def agent(exe, env, conf, data, fixture):
    return run(exe, env, "agent", "--once", "--config", conf, "--data-dir", data,
               "--wifi-fixture", fixture)


def box_text(data):
    text = (data / "report-outbox.tsv").read_text(encoding="ascii")
    assert TOKEN_A not in text and TOKEN_B not in text
    return text


def product_walk(exe, env, root):
    standard = config(root / "standalone.conf")
    hub = hub_config(root / "hub.conf")
    weak = wifi(root / "weak.wifi", 95, -83)
    healthy = wifi(root / "healthy.wifi", 10, -50)
    with dashboard(exe, env, standard, root / "plain") as port:
        assert request(port, "GET", "/")[0] == 200
        assert request(port, "GET", "/api/machines")[0] == 404
        assert request(port, "POST", REPORT, token=TOKEN_A, text="invalid")[0] == 404
    run(exe, env, "agent", "--once", "--config", hub, "--data-dir", root / "never-probe", expect=2)
    assert not (root / "never-probe").exists()
    bad = config(root / "invalid-route.conf", "report_role=reporter", f"report_machine={WEAK}",
                 "report_address=192.0.2.4", "report_port=18765", f"report_token={TOKEN_A}")
    run(exe, env, "agent", "--once", "--config", bad, "--data-dir", root / "never-connect", expect=2)
    assert not (root / "never-connect").exists()
    a_data, b_data = root / "a", root / "b"
    with dashboard(exe, env, hub, root / "hub") as port:
        second = run(exe, env, "dashboard", "--ephemeral", "--config", hub, "--data-dir",
                     root / "hub", expect=4)
        assert "locked" in second.stderr and not second.stdout
        assert {m["connection"] for m in machines(port).values()} == {"waiting"}
        raw = f"v1\t{WEAK}\t1\t0\n42\tsample\ttcp\t10\t0\t-\t-\n"
        assert request(port, "POST", REPORT, token=TOKEN_B, text=raw)[0] == 401
        assert request(port, "POST", REPORT, text=raw)[0] == 401
        assert request(port, "POST", REPORT, token=TOKEN_A, text=raw, duplicate=True)[0] == 401
        assert request(port, "POST", REPORT, token=TOKEN_A, text=raw + "trailing")[0] == 400
        assert request(port, "POST", REPORT, token=TOKEN_A, text=raw.replace("\t1\t0", "\t2\t0"))[0] == 409
        assert not list((root / "hub").glob("report-host-*.tsv"))
        a = reporter_config(root / "a.conf", WEAK, TOKEN_A, port)
        b = reporter_config(root / "b.conf", HEALTHY, TOKEN_B, port)
        redacted = run(exe, env, "config", "--config", a).stdout
        assert "report_role=reporter" in redacted and "report_token=" not in redacted
        assert "report_peers=" not in run(exe, env, "config", "--config", hub).stdout
        assert "delivery deferred" not in agent(exe, env, a, a_data, weak).stderr
        assert "delivery deferred" not in agent(exe, env, b, b_data, healthy).stderr
        with dashboard(exe, env, a, a_data) as read_only:
            assert request(read_only, "GET", "/")[0] == 200
            assert request(read_only, "POST", REPORT, token=TOKEN_A, text=raw)[0] == 404
        data = machines(port)
        assert data[WEAK]["wifi"] == "weak" and data[HEALTHY]["wifi"] == "healthy"
        assert data[WEAK]["readings"][0]["driver_link_score"] == 95
        assert data[HEALTHY]["readings"][0]["driver_link_score"] == 10
        assert data[WEAK]["readings"][0]["sequence"] == data[HEALTHY]["readings"][0]["sequence"] == 1
        at = data[HEALTHY]["readings"][0]["reporter_time_s"]
        score_only = f"v1\t{HEALTHY}\t2\t0\n{at}\tsample\twifi\t-\t0\t-\t10\n"
        assert request(port, "POST", REPORT, token=TOKEN_B, text=score_only)[0] == 200
        unclassified = machines(port)[HEALTHY]
        assert unclassified["wifi"] == "unknown"
        assert unclassified["readings"][-1]["signal_dbm"] is None
        assert unclassified["readings"][-1]["driver_link_score"] == 10
        assert len(local_rows(a_data)) == len(local_rows(b_data)) == 1
        assert "ready;" not in box_text(a_data) + box_text(b_data)
        for item in (root / "hub").glob("report-host-*.tsv"):
            raw_file = item.read_text(encoding="ascii")
            assert "fixture0" not in raw_file and TOKEN_A not in raw_file and TOKEN_B not in raw_file
        assert request(port, "GET", "/fixture/snapshot")[0] == 404
        page_code, page, headers = request(port, "GET", "/")
        assert page_code == 200 and "Machine comparison" in page and "/hub.js" in page
        assert "Content-Security-Policy" in headers
    print("BM012 native roles: standalone unchanged; explicit hub and two isolated reporters; auth and redaction verified.")


class NumericRelay(http.server.ThreadingHTTPServer):
    def server_bind(self):
        # HTTPServer.server_bind normally calls getfqdn even on loopback.
        TCPServer.server_bind(self)
        self.server_name = HOST
        self.server_port = self.server_address[1]

    def get_request(self):
        conn, address = super().get_request()
        conn.settimeout(2.0)
        return conn, address


@contextmanager
def lose_reply(hub_port):
    class DropAck(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_):
            return
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"])).decode("ascii")
            assert self.path == REPORT
            assert self.headers["Authorization"] == "Bearer " + TOKEN_A
            status, ack, _ = request(hub_port, "POST", REPORT, token=TOKEN_A, text=body)
            assert status == 200 and ack.startswith("ack-v1")
            self.send_response(200)
            self.send_header("Content-Length", str(len(ack.encode("ascii"))))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(ack.encode("ascii")[:6])
            self.close_connection = True
    with patch("socket.getfqdn", side_effect=AssertionError("relay must not invoke DNS")):
        server = NumericRelay((HOST, 0), DropAck)
    with server:
        assert server.server_name == HOST and server.server_port > 0
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            worker.join(timeout=5)


def recovery_walk(exe, env, root):
    hub = hub_config(root / "recovery-hub.conf")
    weak = wifi(root / "recovery-weak.wifi", 22, -84)
    conf = root / "recovery-agent.conf"
    source = root / "recovery-source"
    hub_data = root / "recovery-hub"
    # Hold an ephemeral but non-listening socket to prevent another test from
    # occupying the refused port. No external destination is involved.
    with socket.socket() as closed:
        closed.bind((HOST, 0))
        reporter_config(conf, WEAK, TOKEN_A, closed.getsockname()[1])
        assert "delivery deferred" in agent(exe, env, conf, source, weak).stderr
        assert "delivery deferred" in agent(exe, env, conf, source, weak).stderr
    assert len(local_rows(source)) == 2 and box_text(source).count("ready;") == 2
    with dashboard(exe, env, hub, hub_data) as actual_hub:
        with lose_reply(actual_hub) as relay:
            reporter_config(conf, WEAK, TOKEN_A, relay)
            assert "delivery deferred" in agent(exe, env, conf, source, weak).stderr
        first = machines(actual_hub)[WEAK]
        assert [r["sequence"] for r in first["readings"]] == [1]
        assert len(local_rows(source)) == 3 and box_text(source).count("ready;") == 3
    with dashboard(exe, env, hub, hub_data) as actual_hub:
        reporter_config(conf, WEAK, TOKEN_A, actual_hub)
        assert "delivery deferred" not in agent(exe, env, conf, source, weak).stderr
        later = machines(actual_hub)[WEAK]
        assert [r["sequence"] for r in later["readings"]] == [1, 2, 3, 4]
        assert later["readings"][0] == first["readings"][0]
        assert len(local_rows(source)) == 4 and "ready;" not in box_text(source)
    print("BM012 native outage: FIFO and local history survive reporter/hub restarts and a short response after hub write.")


def main():
    exe = os.path.abspath(sys.argv[1])
    with tempfile.TemporaryDirectory(prefix="barometer-native-report-") as scratch:
        root = Path(scratch)
        home = root / "home"
        home.mkdir()
        env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / "config"),
                   XDG_DATA_HOME=str(home / "data"))
        product_walk(exe, env, root)
        recovery_walk(exe, env, root)


if __name__ == "__main__":
    main()
