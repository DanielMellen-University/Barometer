#!/usr/bin/env python3
"""Exercise the native derived dashboard only on an ephemeral 127.0.0.1 socket."""

import http.client
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import subprocess
import sys
import tempfile
import time


def launch(exe, cfg, data, env, tmp):
    child = subprocess.Popen(
        [exe, "dashboard", "--config", str(cfg), "--data-dir", str(data), "--ephemeral"],
        cwd=tmp,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(child.stdout, selectors.EVENT_READ)
            assert selector.select(10), "dashboard did not report its bound loopback port"
        line = child.stdout.readline()
        match = re.fullmatch(r"Dashboard listening on http://127\.0\.0\.1:([1-9][0-9]{0,4})/\n", line)
        assert match, (line, child.poll())
        return child, int(match[1])
    except BaseException:
        if child.poll() is None:
            child.terminate()
        try:
            _, stderr = child.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            child.kill()
            _, stderr = child.communicate(timeout=5)
        if stderr:
            print(stderr, file=sys.stderr)
        raise


def get(port, path, *, host=None, method="GET"):
    # HTTPConnection is scoped to the numeric loopback address even when a
    # rejected Host value is supplied. No external network or resolver is used.
    headers = {"Host": host} if host is not None else {}
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request(method, path, headers=headers)
        response = connection.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        connection.close()


def decoded(port, path, status=200, **kwargs):
    returned, headers, body = get(port, path, **kwargs)
    assert returned == status, (path, returned, body[:256])
    assert headers["Content-Type"].startswith("application/json"), headers
    assert headers["Cache-Control"] == "no-store", headers
    assert b"synthetic-radio" not in body
    assert b"fixture.invalid" not in body
    assert b"192.0.2.10" not in body
    return json.loads(body)


def check_dashboard_javascript(exe, tmp, env, node, asset):
    # Dense default 15-second raw samples for the last day, with a week
    # of existing minute rollups behind them. No measurements are run.
    cfg = tmp / "dense.cfg"
    cfg.write_text("router=192.0.2.1\ninterval_seconds=15\nretention_days=14\n", encoding="utf-8")
    data = tmp / "dense-history"
    data.mkdir(mode=0o700)
    now = int(time.time())
    current_hour = now // 3600 * 3600
    last = now - 12
    raw_start = current_hour - 24 * 3600
    for hour in range(raw_start - 6 * 86400, raw_start, 3600):
        lines = [f"barometer-history-v1\tminute\t{hour}\n"]
        for second in range(hour, hour + 3600, 60):
            latency = 12000 + second % 3200
            lines.append(f"{second}\trouter\ttcp\t4\t0\t4\t{4*latency}\t{latency}\t{latency}\t0\t0\t0\t0\n")
        (data / f"minute-{hour}.tsv").write_text("".join(lines), encoding="utf-8")
    for hour in range(raw_start, current_hour + 1, 3600):
        lines = [f"barometer-history-v1\traw\t{hour}\n"]
        for second in range(hour, min(hour + 3600, last), 15):
            latency = 22000 + second % 3100
            lines.append(f"{second}\trouter\ttcp\t{latency}\t0\t-\t-\n")
        if hour <= last < hour + 3600:
            lines.append(f"{last}\trouter\ttcp\t177000\t0\t-\t-\n")
        (data / f"raw-{hour}.tsv").write_text("".join(lines), encoding="utf-8")
    child, port = launch(exe, cfg, data, env, tmp)
    try:
        subprocess.run([node, str(Path(__file__).with_name("dashboard_helpers.js").resolve()),
                        str(asset), f"http://127.0.0.1:{port}/", str(now), str(data)],
                       cwd=tmp, env=env, check=True, timeout=45)
    finally:
        child.terminate()
        _, stderr = child.communicate(timeout=10)
        assert child.returncode == 0, (child.returncode, stderr)


def main():
    exe = str(Path(sys.argv[1]).resolve(strict=True))
    with tempfile.TemporaryDirectory(prefix="barometer-dashboard-") as temp:
        tmp = Path(temp)
        home = tmp / "home"
        home.mkdir()
        env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / "config"),
                   XDG_DATA_HOME=str(home / "data"))
        cfg = tmp / "config"
        cfg.write_text("router=192.0.2.1\ntargets=192.0.2.10:8443\ndns_names=fixture.invalid\n"
                       "interval_seconds=7\ntimeout_ms=430\nretention_days=5\n", encoding="utf-8")
        data = tmp / "history"
        data.mkdir(mode=0o700)
        now = int(time.time()) - 60
        fixtures = [
            (now - 10, "router\ticmp\t0\t0\t-\t-"),
            (now - 9, "router\ttcp\t-\t1\t-\t-"),
            (now - 8, "192.0.2.10_8443\ticmp\t2300\t0\t-\t-"),
            (now - 7, "fixture.invalid\tdns\t3400\t0\t-\t-"),
            (now - 6, "synthetic-radio\twifi\t-\t0\t-52\t80"),
            (now - 5, "synthetic-radio\twifi\t-\t0\t-\t78"),
            (now - 4, "router\ttcp\t-\t1\t-\t-"),
        ]
        by_hour = {}
        for second, record in fixtures:
            hour = second // 3600 * 3600
            by_hour.setdefault(hour, []).append(f"{second}\t{record}\n")
        for hour, lines in by_hour.items():
            (data / f"raw-{hour}.tsv").write_text(
                f"barometer-history-v1\traw\t{hour}\n" + "".join(lines), encoding="utf-8"
            )
        (data / "unrelated.txt").write_text("fixture not a partition", encoding="utf-8")
        (data / "raw-0.tsv").write_text("barometer-history-v1\traw\t0\ninvalid fixture row\n", encoding="utf-8")
        before = {x.name: x.read_bytes() for x in data.iterdir()}
        invalid = subprocess.run([exe, "dashboard", "--config", str(cfg), "--data-dir", "relative"],
                                 cwd=tmp, env=env, text=True, capture_output=True, timeout=5)
        assert invalid.returncode == 2 and not invalid.stdout
        child, port = launch(exe, cfg, data, env, tmp)
        try:
            assert port != 0
            status = decoded(port, "/api/status")
            assert [row["target_id"] for row in status["targets"]] == [1, 2, 3], status
            assert status["targets"][0]["latest"]["losses"] == 1, status
            assert status["targets"][2]["latest"]["method"] == "dns", status
            win = f"from={now - 10}&until={now - 7}"
            history = decoded(port, "/api/history?target=1&" + win)
            assert [row["at_s"] for row in history["rows"]] == [now - 10, now - 9], history
            assert history["rows"][0]["latency_us"] == 0 and history["rows"][1]["latency_us"] is None
            assert not history["truncated"]
            wifi = decoded(port, f"/api/wifi?from={now - 6}&until={now - 4}")
            assert [row["quality_pct"] for row in wifi["rows"]] == [80, 78], wifi
            assert wifi["rows"][1]["signal_dbm"] is None
            method = decoded(port, "/api/method")
            assert method["method"] == "tcp" and "does not record the fallback reason" in method["message"]
            prefs = decoded(port, "/api/config", host=f"localhost:{port}")
            assert prefs == {"interval_seconds": 7, "timeout_ms": 430, "retention_days": 5,
                             "target_count": 1, "dns_name_count": 1, "wifi_enabled": True}, prefs
            for path, code in [("/api/history?from=0&until=0&target=1", 400),
                               ("/api/history?target=999&" + win, 404),
                               ("/api/wifi?target=1&" + win, 400),
                               ("/api/config?unexpected=1", 400)]:
                assert decoded(port, path, code)["message"]
            assert decoded(port, "/api/config", 403, host="unrelated.invalid")["message"]
            corrupt = decoded(port, "/api/history?target=1&from=0&until=120", 503)
            assert corrupt == {"code": "history_unavailable", "message": "Stored history is unavailable."}
            assert decoded(port, "/api/config") == prefs
            assert decoded(port, "/missing", 404)["message"]
            assert decoded(port, "/api/config", 405, method="POST")["message"]
            for path, media, fragment in [("/", "text/html", b"/dashboard.js"),
                                          ("/dashboard.css", "text/css", b"system-ui"),
                                          ("/dashboard.js", "application/javascript", b"/api/status")]:
                code, headers, body = get(port, path)
                assert code == 200 and headers["Content-Type"].startswith(media), (path, code, headers)
                assert headers["Cache-Control"] == "no-store"
                assert "frame-ancestors 'none'" in headers["Content-Security-Policy"] and fragment in body
            assert {x.name: x.read_bytes() for x in data.iterdir()} == before
            node = shutil.which("node")
            if node:
                asset = tmp / "served-dashboard.js"
                asset.write_bytes(get(port, "/dashboard.js")[2])
                check_dashboard_javascript(exe, tmp, env, node, asset)
            else:
                assert not os.environ.get("GITHUB_ACTIONS"), "CI must run the dashboard's JavaScript checks"
                print("dashboard JS checks not run: Node is not available")
            print("native dashboard loopback: five API routes, three static assets, redaction, bounds, errors, recovery and read-only history passed")
        finally:
            child.terminate()
            _, stderr = child.communicate(timeout=10)
            assert child.returncode == 0, (child.returncode, stderr)


if __name__ == "__main__":
    main()
