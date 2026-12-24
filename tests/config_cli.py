#!/usr/bin/env python3
"""Exercise live config printing with synthetic fixture files only.

Every config file lives in a disposable temporary folder selected with
--config, XDG_CONFIG_HOME or HOME. No real user config is read, no
probe or listener is started, and the only host file the program may
consult is the read-only kernel route table for an unset router, so
router assertions accept either none or one IPv4 address.
"""
import os
import re
import subprocess
import sys
import tempfile


def run(exe, args, env, expect=0):
    proc = subprocess.run(
        [exe, *args], capture_output=True, text=True, env=env, timeout=30
    )
    assert proc.returncode == expect, (args, proc.returncode, proc.stdout, proc.stderr)
    return proc


def settings(text):
    out = {}
    for line in text.splitlines():
        if line and not line.startswith("#"):
            key, _, value = line.partition("=")
            out[key] = value
    return out


def main():
    exe = os.path.abspath(sys.argv[1])
    with tempfile.TemporaryDirectory(prefix="barometer-config-") as tmp:
        home = os.path.join(tmp, "home")
        xdg = os.path.join(tmp, "xdg")
        os.makedirs(home)
        os.makedirs(xdg)
        env = dict(os.environ, HOME=home, XDG_CONFIG_HOME=xdg)

        # No config file anywhere: defaults print, nothing is created.
        proc = run(exe, ["config"], env)
        assert proc.stderr == ""
        assert proc.stdout.startswith(
            "# source: defaults (no config file at %s)\n"
            % os.path.join(xdg, "barometer", "config")
        ), proc.stdout
        got = settings(proc.stdout)
        assert re.fullmatch(r"none|\d+\.\d+\.\d+\.\d+", got.pop("router")), got
        assert got == {
            "targets": "none",
            "dns_names": "none",
            "interval_seconds": "15",
            "timeout_ms": "500",
            "retention_days": "14",
            "data_folder": "barometer",
            "dashboard_address": "127.0.0.1",
            "dashboard_port": "8765",
        }, got
        assert os.listdir(home) == [] and os.listdir(xdg) == []

        # Explicit synthetic fixture through both --config forms.
        fixture = os.path.join(tmp, "fixture-config")
        with open(fixture, "w", encoding="utf-8") as fh:
            fh.write(
                "# synthetic fixture only\n"
                "router=none\n"
                "targets=192.0.2.4:443,198.51.100.7:80\n"
                "dns_names=Resolver.fixture.invalid\n"
                "interval_seconds=30\n"
                "timeout_ms=750\n"
                "retention_days=21\n"
                "data_folder=history/day-1\n"
                "dashboard_address=127.0.0.2\n"
                "dashboard_port=9090\n"
            )
        want = (
            "# source: file %s\n"
            "router=none\n"
            "targets=192.0.2.4:443,198.51.100.7:80\n"
            "dns_names=resolver.fixture.invalid\n"
            "interval_seconds=30\n"
            "timeout_ms=750\n"
            "retention_days=21\n"
            "data_folder=history/day-1\n"
            "dashboard_address=127.0.0.2\n"
            "dashboard_port=9090\n" % fixture
        )
        for args in (["config", "--config", fixture], ["--config", fixture]):
            proc = run(exe, args, env)
            assert proc.stdout == want, proc.stdout
            assert proc.stderr == ""

        # The default app-owned path is picked up when present.
        default_dir = os.path.join(xdg, "barometer")
        os.makedirs(default_dir)
        with open(os.path.join(default_dir, "config"), "w", encoding="utf-8") as fh:
            fh.write("router=none\ninterval_seconds=45\n")
        proc = run(exe, ["config"], env)
        got = settings(proc.stdout)
        assert got["router"] == "none" and got["interval_seconds"] == "45", got
        assert proc.stdout.startswith(
            "# source: file %s\n" % os.path.join(default_dir, "config")
        ), proc.stdout

        # HOME fallback when XDG_CONFIG_HOME is not absolute.
        home_cfg = os.path.join(home, ".config", "barometer")
        os.makedirs(home_cfg)
        with open(os.path.join(home_cfg, "config"), "w", encoding="utf-8") as fh:
            fh.write("router=none\ninterval_seconds=50\n")
        proc = run(exe, ["config"], dict(env, XDG_CONFIG_HOME="relative"))
        assert settings(proc.stdout)["interval_seconds"] == "50", proc.stdout

        # Bad values and unknown keys fail with the physical line number.
        bad = os.path.join(tmp, "bad-config")
        with open(bad, "w", encoding="utf-8") as fh:
            fh.write("# note\n\ninterval_seconds=0\n")
        proc = run(exe, ["config", "--config", bad], env, expect=2)
        assert proc.stdout == ""
        assert proc.stderr == (
            "config error in %s: line 3: invalid setting value\n" % bad
        ), proc.stderr
        with open(bad, "w", encoding="utf-8") as fh:
            fh.write("interval_seconds=30\nmystery_key=1\n")
        proc = run(exe, ["--config", bad], env, expect=2)
        assert proc.stderr == (
            "config error in %s: line 2: unknown setting\n" % bad
        ), proc.stderr
        assert "mystery_key" not in proc.stderr

        # A present but invalid default file is an error, never a
        # silent fall back to defaults.
        with open(os.path.join(default_dir, "config"), "w", encoding="utf-8") as fh:
            fh.write("dashboard_port=80\n")
        proc = run(exe, ["config"], env, expect=2)
        assert "line 1: invalid setting value" in proc.stderr, proc.stderr

        # Explicit selection never falls back: missing, directory and
        # symlink selections are unavailable, oversized is rejected.
        missing = os.path.join(tmp, "missing-config")
        proc = run(exe, ["--config", missing], env, expect=4)
        assert proc.stderr == "config file unavailable: %s\n" % missing, proc.stderr
        proc = run(exe, ["--config", tmp], env, expect=4)
        assert "config file unavailable" in proc.stderr, proc.stderr
        link = os.path.join(tmp, "link-config")
        os.symlink(fixture, link)
        proc = run(exe, ["--config", link], env, expect=4)
        assert "config file unavailable" in proc.stderr, proc.stderr
        big = os.path.join(tmp, "big-config")
        with open(big, "w", encoding="utf-8") as fh:
            fh.write("#" + "x" * 9000 + "\n")
        proc = run(exe, ["--config", big], env, expect=2)
        assert "configuration exceeds 8192 bytes" in proc.stderr, proc.stderr

        # Invalid arguments exit 2 before any file access.
        for args in (
            ["config", "extra"],
            ["config", "--config"],
            ["config", "--config", "../escape"],
            ["--config", fixture, "extra"],
        ):
            proc = run(exe, args, env, expect=2)
            assert proc.stdout == ""
            assert proc.stderr == (
                "Invalid config arguments. Run barometer --help.\n"
            ), proc.stderr

    print("native barometer config cli: passed")


if __name__ == "__main__":
    main()
