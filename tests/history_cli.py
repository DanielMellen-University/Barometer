#!/usr/bin/env python3
"""Exercise explicit history storage in a disposable temporary folder.

Synthetic records and fixed timestamps only. No real user history
folder, network target or Wi-Fi device is touched.
"""
import os
import stat
import subprocess
import sys
import tempfile


def run(exe, args, env=None, expect=0):
    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    proc = subprocess.run(
        [exe, *args], capture_output=True, text=True, env=full_env, timeout=30
    )
    assert proc.returncode == expect, (args, proc.returncode, proc.stdout, proc.stderr)
    return proc


def main():
    exe = os.path.abspath(sys.argv[1])
    with tempfile.TemporaryDirectory(prefix="barometer-history-") as tmp:
        data = os.path.join(tmp, "barometer")

        # Query and roll never create the folder.
        proc = run(exe, ["history", "--data-dir", data, "query", "0", "3600"])
        assert proc.stdout == ""
        proc = run(exe, ["history", "--data-dir", data, "roll", "90000"])
        assert proc.stdout == "nothing to roll\n"
        assert not os.path.exists(data)

        # Invalid arguments exit 2 before any filesystem access.
        proc = run(
            exe,
            ["history", "--data-dir", data, "record", "0", "../outside", "tcp", "1"],
            expect=2,
        )
        assert proc.stdout == ""
        assert "Invalid history arguments" in proc.stderr
        assert not os.path.exists(data)

        # Record probe, loss and Wi-Fi samples with fixed timestamps.
        for args in (
            ["record", "0", "local", "tcp", "1250"],
            ["record", "61", "local", "tcp", "lost"],
            ["record", "62", "radio", "wifi", "-61", "67"],
        ):
            proc = run(exe, ["history", "--data-dir", data, *args])
            assert proc.stdout == "history sample stored\n"
        assert stat.S_IMODE(os.stat(data).st_mode) == 0o700
        raw_path = os.path.join(data, "raw-0.tsv")
        assert stat.S_IMODE(os.stat(raw_path).st_mode) == 0o600
        with open(raw_path, encoding="utf-8") as fh:
            assert fh.read() == (
                "barometer-history-v1\traw\t0\n"
                "0\tlocal\ttcp\t1250\t0\t-\t-\n"
                "61\tlocal\ttcp\t-\t1\t-\t-\n"
                "62\tradio\twifi\t-\t0\t-61\t67\n"
            )

        # A half-written last line is dropped on the next append.
        with open(raw_path, "a", encoding="utf-8") as fh:
            fh.write("120\tlocal\ttc")
        run(exe, ["history", "--data-dir", data, "record", "180", "local", "dns", "0"])
        proc = run(exe, ["history", "--data-dir", data, "query", "0", "3600"])
        assert proc.stdout == (
            "# tier=raw hour=0\n"
            "0\tlocal\ttcp\t1250\t0\t-\t-\n"
            "61\tlocal\ttcp\t-\t1\t-\t-\n"
            "62\tradio\twifi\t-\t0\t-61\t67\n"
            "180\tlocal\tdns\t0\t0\t-\t-\n"
        )

        # Roll raw to minute summaries after 24 hours, then to hour
        # summaries after seven days, reading back each tier.
        proc = run(exe, ["history", "--data-dir", data, "roll", "90000"])
        assert proc.stdout == "rolled raw-0.tsv -> minute-0.tsv\n"
        assert sorted(os.listdir(data)) == ["daily-0.tsv", "minute-0.tsv"]
        proc = run(exe, ["history", "--data-dir", data, "query", "0", "86400"])
        assert proc.stdout.startswith("# tier=minute hour=0\n")
        assert "60\tlocal\ttcp\t1\t1\t0\t0\t0\t0\t0\t0\t0\t0\n" in proc.stdout
        proc = run(exe, ["history", "--data-dir", data, "roll", "608400"])
        assert proc.stdout == "rolled minute-0.tsv -> hour-0.tsv\n"
        proc = run(exe, ["history", "--data-dir", data, "query", "0", "604800"])
        assert proc.stdout == (
            "# tier=hour hour=0\n"
            "0\tlocal\ttcp\t2\t1\t1\t1250\t1250\t1250\t0\t0\t0\t0\n"
            "0\tradio\twifi\t1\t0\t0\t0\t0\t0\t1\t-61\t1\t67\t-61\t-61\t67\t67\n"
            "0\tlocal\tdns\t1\t0\t1\t0\t0\t0\t0\t0\t0\t0\n"
        )

        # A symlinked partition leaf is refused, never followed.
        link_dir = os.path.join(tmp, "linked")
        os.mkdir(link_dir, 0o700)
        outside = os.path.join(tmp, "outside.tsv")
        with open(outside, "w", encoding="utf-8") as fh:
            fh.write("keep me\n")
        os.symlink(outside, os.path.join(link_dir, "raw-0.tsv"))
        run(
            exe,
            ["history", "--data-dir", link_dir, "record", "0", "local", "tcp", "1"],
            expect=4,
        )
        with open(outside, encoding="utf-8") as fh:
            assert fh.read() == "keep me\n"

        # Default folder follows XDG_DATA_HOME, then HOME.
        xdg = os.path.join(tmp, "xdg")
        run(
            exe,
            ["history", "record", "0", "local", "tcp", "10"],
            env={"XDG_DATA_HOME": xdg, "HOME": os.path.join(tmp, "home")},
        )
        assert os.path.isfile(os.path.join(xdg, "barometer", "raw-0.tsv"))
        home = os.path.join(tmp, "home2")
        run(
            exe,
            ["history", "record", "0", "local", "tcp", "10"],
            env={"XDG_DATA_HOME": "relative", "HOME": home},
        )
        assert os.path.isfile(
            os.path.join(home, ".local", "share", "barometer", "raw-0.tsv")
        )
    print("native barometer history storage: passed")


if __name__ == "__main__":
    main()
