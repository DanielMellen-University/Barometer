#!/usr/bin/env python3
"""Exercise install.sh and uninstall.sh with a temporary HOME.

A stub systemctl earlier on PATH records its arguments, so the real
systemd user manager is never contacted. No sudo is used.
"""
import os
import stat
import subprocess
import sys
import tempfile

STUB = """#!/bin/sh
printf '%s\\n' "$*" >> "$SYSTEMCTL_LOG"
exit 0
"""


def mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)


def main():
    binary = os.path.abspath(sys.argv[1])
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with tempfile.TemporaryDirectory(prefix="barometer-service-") as tmp:
        home = os.path.join(tmp, "home")
        stub_dir = os.path.join(tmp, "stub")
        os.makedirs(home)
        os.makedirs(stub_dir)
        stub = os.path.join(stub_dir, "systemctl")
        with open(stub, "w", encoding="utf-8") as fh:
            fh.write(STUB)
        os.chmod(stub, 0o755)
        log = os.path.join(tmp, "systemctl.log")
        env = {"HOME": home, "PATH": stub_dir + os.pathsep + os.environ.get("PATH", ""),
               "SYSTEMCTL_LOG": log, "BAROMETER_BIN": binary}

        def run(script, expect=0, extra=None):
            e = dict(env)
            if extra:
                e.update(extra)
            proc = subprocess.run(["sh", os.path.join(root, "scripts", script)], cwd=tmp,
                                  capture_output=True, text=True, env=e, timeout=30)
            assert proc.returncode == expect, (script, proc.returncode, proc.stdout, proc.stderr)
            return proc

        def calls():
            if not os.path.exists(log):
                return []
            with open(log, encoding="utf-8") as fh:
                return fh.read().splitlines()

        # The unit runs the agent as a simple user service.
        with open(os.path.join(root, "barometer.service"), encoding="utf-8") as fh:
            unit_text = fh.read()
        for section in ("[Unit]", "[Service]", "[Install]"):
            assert section in unit_text, section
        assert "Type=simple" in unit_text

        installed = os.path.join(home, ".local", "bin", "barometer")
        unit = os.path.join(home, ".config", "systemd", "user", "barometer.service")

        # Install copies the binary and unit, then reloads and enables.
        proc = run("install.sh")
        assert os.path.isfile(installed) and os.access(installed, os.X_OK)
        assert mode(installed) == 0o755
        with open(installed, "rb") as a, open(binary, "rb") as b:
            assert a.read() == b.read()
        assert os.path.isfile(unit) and mode(unit) == 0o644
        with open(unit, encoding="utf-8") as fh:
            text = fh.read()
        assert "WantedBy=default.target" in text
        assert "ExecStart=%h/.local/bin/barometer agent" in text
        assert calls() == ["--user daemon-reload", "--user enable barometer.service"], calls()
        assert "enabled barometer.service" in proc.stdout
        version = subprocess.run([installed, "--version"], capture_output=True, text=True, env=env)
        assert version.returncode == 0 and version.stdout.startswith("barometer ")

        # Installing again is idempotent.
        run("install.sh")
        assert os.path.isfile(installed) and os.path.isfile(unit)

        # Uninstall disables the unit and removes both files, keeping data.
        data = os.path.join(home, ".local", "share", "barometer")
        os.makedirs(data)
        os.remove(log)
        proc = run("uninstall.sh")
        assert not os.path.exists(installed)
        assert not os.path.exists(unit)
        assert os.path.isdir(data)
        assert calls()[0] == "--user disable --now barometer.service", calls()
        assert "--user daemon-reload" in calls()

        # Uninstalling when nothing is installed still succeeds.
        run("uninstall.sh")

        # XDG_CONFIG_HOME moves the unit folder.
        xdg = os.path.join(tmp, "xdg")
        run("install.sh", extra={"XDG_CONFIG_HOME": xdg})
        assert os.path.isfile(os.path.join(xdg, "systemd", "user", "barometer.service"))
        assert not os.path.exists(unit)
        run("uninstall.sh", extra={"XDG_CONFIG_HOME": xdg})
        assert not os.path.exists(os.path.join(xdg, "systemd", "user", "barometer.service"))

        # A missing binary fails before touching systemctl.
        os.remove(log)
        run("install.sh", expect=1, extra={"BAROMETER_BIN": os.path.join(tmp, "missing")})
        assert not os.path.exists(installed)
        assert calls() == []
    print("native barometer service scripts: temporary HOME install, enable, and clean removal passed")


if __name__ == "__main__":
    main()
