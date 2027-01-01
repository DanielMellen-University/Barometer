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


def get(port, path, *, host=None, method="GET", timeout=5):
    # HTTPConnection is scoped to the numeric loopback address even when a
    # rejected Host value is supplied. No external network or resolver is used.
    headers = {"Host": host} if host is not None else {}
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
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


def check_diagnoses(exe, tmp, env):
    cfg = tmp / "diagnoses.cfg"
    cfg.write_text("router=192.0.2.1\ntargets=192.0.2.10:8443\ndns_names=router\n"
                   "interval_seconds=5\n", encoding="utf-8")
    data = tmp / "diagnosis-history"
    data.mkdir(mode=0o700)
    measured = [
        (86394, 12000, 21000, 1900, -55),
        (86399, 160000, 21000, 1900, -55),
        (86404, 172000, 390000, 1900, -84),
        (86409, 11000, None, None, -54),
    ]
    by_hour = {}
    for at, router, endpoint, dns, radio in measured:
        def probe(label, method, value):
            return f"{at}\t{label}\t{method}\t{value if value is not None else '-'}\t{int(value is None)}\t-\t-\n"

        rows = by_hour.setdefault(at // 3600 * 3600, [])
        rows.extend((probe("router", "tcp" if at == 86404 else "icmp", router),
                     probe("192.0.2.10_8443", "tcp", endpoint),
                     probe("router", "dns", dns),
                     f"{at}\tsynthetic-radio\twifi\t-\t0\t{radio}\t72\n"))
    for hour, lines in by_hour.items():
        (data / f"raw-{hour}.tsv").write_text(
            f"barometer-history-v1\traw\t{hour}\n" + "".join(lines), encoding="utf-8")
    (data / "minute-7200.tsv").write_text("barometer-history-v1\tminute\t7200\n", encoding="utf-8")
    (data / "raw-0.tsv").write_text("barometer-history-v1\traw\t0\n1\trouter", encoding="utf-8")
    before = {path.name: path.read_bytes() for path in data.iterdir()}
    child, port = launch(exe, cfg, data, env, tmp)
    try:
        route = "/api/diagnoses?"
        report = decoded(port, route + "from=86399&until=86409")
        assert (report["from_s"], report["until_s"]) == (86399, 86409)
        first, second = report["events"]
        assert first["first_observed_at_s"] == first["last_observed_at_s"] == 86399
        assert first["kind"] == "lag" and first["cause"] == "router" and "160.000 ms" in first["message"]
        assert first["affected"] == [{"target_id": 1, "kind": "router"}]
        assert second["first_observed_at_s"] == 86404 and second["cause"] == "wifi"
        assert second["affected"] == [{"target_id": 1, "kind": "router"}, {"target_id": 2, "kind": "endpoint"}]
        assert "recovered" not in second["message"] and "download" not in second["message"]
        coverage = {x["target"]["target_id"]: x for x in report["coverage"]}
        assert coverage[1]["confirmed_lag_starts_s"] == [86399] and coverage[1]["lag_count"] == 1
        assert coverage[2]["confirmed_lag_starts_s"] == [86404] and coverage[2]["lag_count"] == 1
        assert coverage[3]["target"]["kind"] == "dns" and coverage[3]["lag_count"] == 0
        assert coverage[None]["target"]["kind"] == "wifi" and coverage[None]["lag_count"] is None
        continued = decoded(port, route + "from=86404&until=86409")
        assert continued["coverage"][0]["lag_count"] == 0
        assert continued["coverage"][0]["confirmed_lag_starts_s"] == []
        assert continued["coverage"][1]["confirmed_lag_starts_s"] == [86404]
        loss = decoded(port, route + "from=86409&until=86410")
        assert loss["events"][0]["kind"] == "probe_loss"
        assert loss["events"][0]["affected"] == [{"target_id": 2, "kind": "endpoint"}]
        assert loss["coverage"][1]["lag_count"] is None
        no_data = decoded(port, route + "from=90000&until=90010")
        assert not no_data["events"] and all(row["lag_count"] is None for row in no_data["coverage"])
        assert decoded(port, route + "from=7200&until=7205", 503)["code"] == "diagnosis_raw_expired"
        assert decoded(port, route + "from=0&until=2", 503)["code"] == "history_unavailable"
        assert decoded(port, route + "from=0&until=3601", 400)["code"] == "invalid_request"
        assert decoded(port, route + "from=0&until=1&target=1", 400)["code"] == "invalid_request"
        assert decoded(port, route + "from=0&until=1", 403, host="unrelated.invalid")
        assert decoded(port, route + "from=0&until=1", 405, method="POST")
        assert decoded(port, route + "from=86399&until=86409") == report
        node = shutil.which("node")
        if node:
            code, headers, javascript = get(port, "/dashboard.js")
            assert code == 200 and headers["Content-Type"].startswith("application/javascript")
            asset = tmp / "served-diagnoses.js"
            asset.write_bytes(javascript)
            subprocess.run([node, str(Path(__file__).with_name("dashboard_helpers.js").resolve()),
                            str(asset), "--native-diagnoses"], cwd=tmp, env=env,
                           input=json.dumps(report), text=True, check=True, timeout=10)
        else:
            assert not os.environ.get("GITHUB_ACTIONS"), "CI must exercise the served diagnosis decoder"
        assert {path.name: path.read_bytes() for path in data.iterdir()} == before
        print("native diagnoses: half-open exact rounds, typed attribution, continuity, redaction and fail-closed history passed")
    finally:
        child.terminate()
        _, stderr = child.communicate(timeout=10)
        assert child.returncode == 0, (child.returncode, stderr)


def check_diagnosis_missing_hour(exe, tmp, env):
    cfg = tmp / "missing-diagnosis-hour.cfg"
    cfg.write_text("router=192.0.2.1\ninterval_seconds=3600\nwifi_interface=none\n", encoding="utf-8")
    data = tmp / "missing-diagnosis-hour"
    data.mkdir(mode=0o700)
    (data / "raw-0.tsv").write_text("barometer-history-v1\traw\t0\n3599\trouter\ttcp\t2000\t0\t-\t-\n",
                                    encoding="utf-8")
    ending = data / "raw-7200.tsv"

    def put_last(micros):
        ending.write_text(f"barometer-history-v1\traw\t7200\n7200\trouter\ttcp\t{micros}\t0\t-\t-\n",
                          encoding="utf-8")

    put_last(160000)
    child, port = launch(exe, cfg, data, env, tmp)
    try:
        route = "/api/diagnoses?from=3601&until=7201"
        slow = decoded(port, route)
        assert slow["events"][0]["first_observed_at_s"] == slow["events"][0]["last_observed_at_s"] == 7200
        assert not slow["coverage"][0]["complete"] and slow["coverage"][0]["lag_count"] is None
        assert not slow["coverage"][0]["confirmed_lag_starts_s"]
        put_last(2000)
        normal = decoded(port, route)
        assert not normal["events"] and not normal["coverage"][0]["complete"]
        assert normal["coverage"][0]["lag_count"] is None
        put_last(160000)
        (data / "minute-3600.tsv").write_text("barometer-history-v1\tminute\t3600\n", encoding="utf-8")
        context_only = decoded(port, "/api/diagnoses?from=7200&until=7201")
        assert not context_only["coverage"][0]["confirmed_lag_starts_s"]
        assert context_only["coverage"][0]["lag_count"] is None
        (data / "raw-3600.tsv").write_text("barometer-history-v1\traw\t3600\n3601\trouter\ttcp\t3000\t0\t-\t-\n",
                                          encoding="utf-8")
        sparse = decoded(port, route)
        assert sparse["coverage"][0]["complete"] and sparse["coverage"][0]["lag_count"] == 1
        assert sparse["coverage"][0]["confirmed_lag_starts_s"] == [7200]
        print("native diagnoses: missing raw partition cannot certify lag starts or zero")
    finally:
        child.terminate()
        _, stderr = child.communicate(timeout=10)
        assert child.returncode == 0, (child.returncode, stderr)


def check_daily_summaries(exe, tmp, env):
    cfg = tmp / "rollups.cfg"
    cfg.write_text("router=192.0.2.1\ndns_names=fixture.invalid\ninterval_seconds=60\n",
                   encoding="utf-8")
    data = tmp / "rollups-history"
    data.mkdir(mode=0o700)
    monday = 4 * 86400 - 1800
    midnight = monday + 86400
    by_hour = {}

    def add(at, row):
        by_hour.setdefault(at // 3600 * 3600, []).append((at, row))

    for at, latency in [(midnight - 65, 2000), (midnight - 5, 160000),
                        (midnight + 5, 170000), (midnight + 20, 0)]:
        add(at, f"router\ttcp\t{latency}\t0\t-\t-")
        add(at, "fixture.invalid\tdns\t20\t0\t-\t-")
    for day in range(3):
        at = monday + day * 86400
        for h, signal, quality in [(7, -50, 80), (8, -52, 79), (8, -53, 78),
                                    (19, -70, 65), (20, -90, 0), (20, -80, 20)]:
            # More than one sample in a local minute and positive fractional offset.
            add(at + h * 3600 + 22 + len(by_hour.get((at + h * 3600) // 3600 * 3600, [])),
                f"synthetic-radio\twifi\t-\t0\t{signal}\t{quality}")
    for hour, rows in by_hour.items():
        body = "".join(f"{at}\t{row}\n" for at, row in sorted(rows))
        (data / f"raw-{hour}.tsv").write_text(f"barometer-history-v1\traw\t{hour}\n" + body,
                                               encoding="utf-8")
    route = "/api/summaries?"
    router = route + f"target=1&from={midnight - 60}&until={midnight + 60}&offset=30"
    wifi = route + f"target=0&from={monday}&until={monday + 3 * 86400}&offset=30"
    resolver = route + f"target=2&from={midnight - 60}&until={midnight + 60}&offset=30"
    child, port = launch(exe, cfg, data, env, tmp)
    try:
        source = decoded(port, router)
        radio = decoded(port, wifi)
        dns = decoded(port, resolver)
        assert [r["day"] for r in source["days"]] == [4, 5]
        assert [r["lag_count"] for r in source["days"]] == [1, 0], source
        assert source["weeks"][0]["lag_count"] == 1
        assert [r["avg_latency_us"] for r in dns["days"]] == [20, 20]
        assert source["days"][1]["avg_latency_us"] == 85000
        assert source["days"][1]["worst_latency_us"] == 170000
        assert radio["weeks"][0]["min_signal_dbm"] == -90
        assert radio["weeks"][0]["max_signal_dbm"] == -50
        assert radio["weeks"][0]["min_quality_pct"] == 0
        assert radio["weeks"][0]["avg_signal_dbm"] == -395 / 6
        assert "3 of 3 comparable days" in radio["weeks"][0]["finding"]
        assert radio["weeks"][0]["lag_count"] is None
        # Drive the real explicit roll entry point well after the raw window.
        command = [exe, "history", "--data-dir", str(data), "roll", str(monday + 10 * 86400)]
        first = subprocess.run(command, cwd=tmp, env=env, check=True, capture_output=True, text=True, timeout=10)
        assert "rolled raw-" in first.stdout, first.stdout
        assert not list(data.glob("raw-*.tsv"))
        daily = {path.name: path.read_bytes() for path in data.glob("daily-*.tsv")}
        assert len(daily) >= 3
        subprocess.run(command, cwd=tmp, env=env, check=True, capture_output=True, text=True, timeout=10)
        assert {path.name: path.read_bytes() for path in data.glob("daily-*.tsv")} == daily
        # Delete only our disposable redundant hour fixtures, not user data.
        for path in data.glob("hour-*.tsv"):
            path.unlink()
        assert decoded(port, router) == source
        assert decoded(port, resolver) == dns
        assert decoded(port, wifi) == radio
        legacy_hour = monday + 4 * 86400 + 1800
        (data / f"hour-{legacy_hour}.tsv").write_text(
            f"barometer-history-v1\thour\t{legacy_hour}\n{legacy_hour}\tsynthetic-radio\twifi\t1\t0\t0\t0\t0\t0\t1\t-66\t1\t0\n",
            encoding="utf-8")
        legacy_read = decoded(port, route + f"target=0&from={legacy_hour}&until={legacy_hour + 3600}&offset=0")
        old = legacy_read["days"][0]
        assert old["avg_signal_dbm"] == -66 and old["avg_quality_pct"] == 0
        assert old["min_signal_dbm"] is None and old["max_quality_pct"] is None
        assert old["coverage"] == "partial"
        empty = decoded(port, route + f"target=1&from={legacy_hour}&until={legacy_hour + 3600}&offset=0")
        assert empty["days"][0]["coverage"] == "unknown" and empty["days"][0]["lag_count"] is None
        assert decoded(port, router + "&changes=61:0", 400)
        assert decoded(port, router, 403, host="outside.invalid")
        assert decoded(port, router, 405, method="POST")
        before = {p.name: p.read_bytes() for p in data.iterdir()}
        node = shutil.which("node")
        if node:
            asset = tmp / "served-rollups.js"
            asset.write_bytes(get(port, "/dashboard.js")[2])
            subprocess.run([node, str(Path(__file__).with_name("dashboard_helpers.js").resolve()),
                            str(asset), "--native-rollups"], cwd=tmp, env=env,
                           input=json.dumps(radio), text=True, check=True, timeout=10)
        else:
            assert not os.environ.get("GITHUB_ACTIONS"), "CI must exercise the served summary decoder"
        assert decoded(port, wifi) == radio
        assert {p.name: p.read_bytes() for p in data.iterdir()} == before
        print("native summaries: local-day and weekly rollups, lag continuity, radio extrema and 30-day archive isolation passed")
    finally:
        child.terminate()
        _, stderr = child.communicate(timeout=10)
        assert child.returncode == 0, (child.returncode, stderr)


def check_dense_daily_summaries(exe, tmp, env):
    # A valid four-slot configuration at a 15-second cadence exceeds
    # the old cross-date 48 MiB cutoff for a 30-day daily archive.
    labels = [letter * 51 + ".test" for letter in "abcd"]
    cfg = tmp / "rollups-dense.cfg"
    cfg.write_text("router=none\nwifi_interface=none\ninterval_seconds=15\ndns_names=" +
                   ",".join(labels) + "\n", encoding="utf-8")
    data = tmp / "rollups-dense"
    data.mkdir(mode=0o700)
    from_s = 100 * 86400
    until_s = from_s + 30 * 86400
    total_bytes = 0
    lag_members = "".join(f"\td:{label}:n" for label in labels)
    for day in range(from_s, until_s, 86400):
        parts = [f"barometer-daily-v1\t{day}\n"]
        for hour in range(day, day + 86400, 3600):
            archive = [f"barometer-history-v1\tminute\t{hour}\n"]
            for second in range(hour, hour + 3600, 60):
                for i, label in enumerate(labels, 1):
                    delay = i * 1000
                    archive.append(f"{second}\t{label}\tdns\t4\t0\t4\t{4 * delay}\t"
                                   f"{delay}\t{delay}\t0\t0\t0\t0\n")
            summary = "".join(archive)
            trace = "barometer-lag-v1\n" + "".join(
                f"{second}\t0{lag_members}\n" for second in range(hour, hour + 3600, 15))
            parts.extend((f"hour\t{hour}\tminute\t{len(summary)}\t{len(trace)}\n", summary, trace))
        text = "".join(parts)
        total_bytes += len(text)
        assert len(text) < 8 * 1024 * 1024
        (data / f"daily-{day}.tsv").write_text(text, encoding="ascii")
    assert total_bytes > 48 * 1024 * 1024
    child, port = launch(exe, cfg, data, env, tmp)
    try:
        started = time.monotonic()
        route = f"/api/summaries?target=1&from={from_s}&until={until_s}&offset=0"
        result = decoded(port, route, timeout=45)
        took = time.monotonic() - started
        rows = result["days"]
        assert len(rows) == 30 and [r["day"] for r in rows] == list(range(100, 130)), rows
        assert all(r["coverage"] == "complete" and r["samples"] == 5760 and
                   r["observed_minutes"] == r["requested_minutes"] == 1440 for r in rows)
        assert all(r["avg_latency_us"] == r["worst_latency_us"] == 1000 and r["loss_pct"] == 0 for r in rows)
        assert rows[0]["lag_count"] is None and all(r["lag_count"] == 0 for r in rows[1:])
        assert sum(r["samples"] for r in result["weeks"]) == 30 * 5760
        assert not any(label in json.dumps(result) for label in labels)
        print(f"native dense summaries: 30 complete days, {total_bytes} archive bytes, {took:.3f}s")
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
            print("native dashboard loopback: dashboard API routes, three static assets, redaction, bounds, errors, recovery and read-only history passed")
        finally:
            child.terminate()
            _, stderr = child.communicate(timeout=10)
            assert child.returncode == 0, (child.returncode, stderr)


        check_diagnoses(exe, tmp, env)
        check_diagnosis_missing_hour(exe, tmp, env)
        check_daily_summaries(exe, tmp, env)
        check_dense_daily_summaries(exe, tmp, env)


if __name__ == "__main__":
    main()
