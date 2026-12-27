#!/usr/bin/env python3
"""Exercise the background agent against loopback targets only.

A local TCP listener on an ephemeral port stands in for the router and
an internet host, DNS uses localhost, and Wi-Fi comes from a synthetic
proc wireless fixture. History goes to a temporary data folder. No root
and no real network access are needed.
"""
import glob
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

WIFI_FIXTURE = (
    "Inter-| sta-|   Quality        |   Discarded packets               | Missed | WE\n"
    " face | tus | link level noise | nwid crypt frag retry misc | beacon | 22\n"
    "laboradio0: 0000   54.  -62.  -95.     0      0    0     0    0        0\n"
)
WIRED_FIXTURE = (
    "Inter-| sta-|   Quality        |   Discarded packets               | Missed | WE\n"
    " face | tus | link level noise | nwid crypt frag retry misc | beacon | 22\n"
)


class Listener:
    def __init__(self):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(64)
        self.port = self.sock.getsockname()[1]
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            conn.close()

    def close(self):
        self.sock.close()


def closed_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def write(path, text):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def rows(data_dir):
    out = []
    for path in sorted(glob.glob(os.path.join(data_dir, "raw-*.tsv"))):
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().split("\n")
        assert lines[0].startswith("barometer-history-v1\traw\t"), lines[0]
        assert lines[-1] == "", "history file must end with a complete line"
        for line in lines[1:-1]:
            fields = line.split("\t")
            assert len(fields) == 7, line
            out.append(fields)
    return out


def rounds_of(records):
    groups = {}
    for row in records:
        groups.setdefault(row[0], []).append(row)
    return groups


def main():
    exe = os.path.abspath(sys.argv[1])
    listener = Listener()
    port = listener.port
    try:
        with tempfile.TemporaryDirectory(prefix="barometer-agent-") as tmp:
            home = os.path.join(tmp, "home")
            os.makedirs(home)
            env = dict(os.environ, HOME=home, XDG_DATA_HOME=os.path.join(home, "share"),
                       XDG_CONFIG_HOME=os.path.join(home, "config"))
            fixture = os.path.join(tmp, "wireless")
            write(fixture, WIFI_FIXTURE)
            wired = os.path.join(tmp, "wired")
            write(wired, WIRED_FIXTURE)
            config = os.path.join(tmp, "config")
            write(config, (
                "router=127.0.0.1\n"
                f"router_tcp_port={port}\n"
                f"targets=127.0.0.1:{port}\n"
                "dns_names=localhost\n"
                "interval_seconds=1\n"
                "timeout_ms=500\n"
            ))

            def run(args, expect=0, timeout=30):
                proc = subprocess.run([exe, *args], capture_output=True, text=True,
                                      env=env, timeout=timeout)
                assert proc.returncode == expect, (args, proc.returncode, proc.stdout, proc.stderr)
                return proc

            # --once runs one round, prints every result and stores it.
            data = os.path.join(tmp, "once")
            proc = run(["agent", "--once", "--config", config, "--data-dir", data,
                        "--wifi-fixture", fixture])
            lines = proc.stdout.splitlines()
            assert lines[-1] == "barometer agent: round 1: stored 4 samples", proc.stdout
            assert lines[0].startswith("router ") and lines[0].split()[1] in ("icmp", "tcp"), lines
            assert lines[1].startswith(f"127.0.0.1_{port} "), lines
            assert lines[2].startswith("localhost dns "), lines
            assert lines[3] == "laboradio0 wifi signal_dbm=-62 quality_pct=54", lines
            assert not lines[0].endswith("lost") and not lines[1].endswith("lost"), lines
            records = rows(data)
            assert len(records) == 4, records
            assert [r[1] for r in records] == ["router", f"127.0.0.1_{port}", "localhost", "laboradio0"]
            assert len({r[0] for r in records}) == 1
            assert records[2][2] == "dns" and records[2][4] == "0"
            assert records[3][2:] == ["wifi", "-", "0", "-62", "54"]
            assert oct(os.stat(data).st_mode & 0o777) == "0o700"

            # Several scheduled rounds append one complete round each.
            data = os.path.join(tmp, "rounds")
            start = time.monotonic()
            proc = run(["agent", "--rounds", "3", "--config", config, "--data-dir", data,
                        "--wifi-fixture", fixture])
            elapsed = time.monotonic() - start
            assert 1.8 <= elapsed < 10, elapsed
            for n in (1, 2, 3):
                assert f"barometer agent: round {n}: stored 4 samples\n" in proc.stdout, proc.stdout
            groups = rounds_of(rows(data))
            assert len(groups) == 3, groups
            for group in groups.values():
                assert len(group) == 4, group
            stamps = sorted(int(s) for s in groups)
            assert stamps[1] - stamps[0] in (0, 1, 2) and stamps[2] - stamps[1] in (0, 1, 2), stamps

            # SIGTERM during the wait finishes cleanly and keeps whole rounds.
            data = os.path.join(tmp, "term")
            proc = subprocess.Popen(
                [exe, "agent", "--config", config, "--data-dir", data, "--wifi-fixture", fixture],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
            time.sleep(2.5)
            proc.send_signal(signal.SIGTERM)
            out, err = proc.communicate(timeout=10)
            assert proc.returncode == 0, (proc.returncode, out, err)
            assert "barometer agent: stopping after round" in out, out
            groups = rounds_of(rows(data))
            assert len(groups) >= 2, groups
            for group in groups.values():
                assert len(group) == 4, group

            # Ctrl+C (SIGINT) is handled the same way.
            data = os.path.join(tmp, "int")
            proc = subprocess.Popen(
                [exe, "agent", "--config", config, "--data-dir", data, "--wifi-fixture", fixture],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
            time.sleep(1.5)
            proc.send_signal(signal.SIGINT)
            out, err = proc.communicate(timeout=10)
            assert proc.returncode == 0, (proc.returncode, out, err)
            assert "barometer agent: stopping after round" in out, out
            for group in rounds_of(rows(data)).values():
                assert len(group) == 4, group

            # A torn trailing line from an earlier crash is dropped, and the
            # next round is appended whole.
            data = os.path.join(tmp, "torn")
            run(["agent", "--once", "--config", config, "--data-dir", data, "--wifi-fixture", fixture])
            raw = glob.glob(os.path.join(data, "raw-*.tsv"))[0]
            with open(raw, "a", encoding="utf-8") as fh:
                fh.write("1798389600\trouter\ttcp\t12")
            run(["agent", "--once", "--config", config, "--data-dir", data, "--wifi-fixture", fixture])
            records = rows(data)
            assert len(records) == 8, records

            # A refused target is recorded as lost and logged as a problem.
            dead = closed_port()
            lost_config = os.path.join(tmp, "lost-config")
            write(lost_config, f"router=none\ntargets=127.0.0.1:{dead}\ninterval_seconds=1\ntimeout_ms=300\n")
            data = os.path.join(tmp, "lost")
            proc = run(["agent", "--once", "--config", lost_config, "--data-dir", data,
                        "--wifi-fixture", wired])
            records = rows(data)
            assert len(records) == 1 and records[0][4] == "1", records
            assert f"barometer agent: round 1: 127.0.0.1_{dead}" in proc.stdout and "lost" in proc.stdout, proc.stdout
            assert f"127.0.0.1_{dead} tcp lost" in proc.stdout.splitlines() or \
                f"127.0.0.1_{dead} icmp lost" in proc.stdout.splitlines(), proc.stdout

            # Without --data-dir, history lands under $XDG_DATA_HOME and the
            # configured data_folder, and the default config path is read.
            default_cfg_dir = os.path.join(home, "config", "barometer")
            os.makedirs(default_cfg_dir)
            write(os.path.join(default_cfg_dir, "config"),
                  f"router=none\ntargets=127.0.0.1:{port}\ndata_folder=barometer/agent\n")
            run(["agent", "--once", "--wifi-fixture", fixture])
            default_data = os.path.join(home, "share", "barometer", "agent")
            assert len(rows(default_data)) == 2, os.listdir(default_data)
            os.remove(os.path.join(default_cfg_dir, "config"))

            # wifi_interface=none turns the Wi-Fi read off, even with a fixture.
            off_config = os.path.join(tmp, "off-config")
            write(off_config, f"router=none\ntargets=127.0.0.1:{port}\nwifi_interface=none\n")
            data = os.path.join(tmp, "wifi-off")
            proc = run(["agent", "--once", "--config", off_config, "--data-dir", data,
                        "--wifi-fixture", fixture])
            records = rows(data)
            assert len(records) == 1 and records[0][1] == f"127.0.0.1_{port}", records
            assert "wifi" not in proc.stdout, proc.stdout

            # Bad arguments and bad files fail before any probe or write.
            data = os.path.join(tmp, "bad")
            run(["agent", "--bogus"], expect=2)
            run(["agent", "--once", "--rounds", "2"], expect=2)
            bad_config = os.path.join(tmp, "bad-config")
            write(bad_config, "interval_seconds=0\n")
            run(["agent", "--once", "--config", bad_config, "--data-dir", data], expect=2)
            run(["agent", "--once", "--config", os.path.join(tmp, "missing"), "--data-dir", data], expect=4)
            run(["agent", "--once", "--config", config, "--data-dir", data,
                 "--wifi-fixture", os.path.join(tmp, "missing-wifi")], expect=4)
            run(["agent", "--once", "--config", config, "--data-dir", "relative"], expect=2)
            assert not os.path.exists(data)
    finally:
        listener.close()
    print("native barometer agent: loopback rounds, --once, signals, torn tail and fixtures passed")


if __name__ == "__main__":
    main()
