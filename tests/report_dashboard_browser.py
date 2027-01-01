#!/usr/bin/env python3
"""Load the built hub in a preinstalled Chrome with synthetic local reports."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from report_cli import HEALTHY, REPORT, TOKEN_A, TOKEN_B, WEAK, dashboard, hub_config, request

sys.path.insert(0, str(Path(__file__).resolve().parent / "bm012_fixture"))
from dashboard_fixture_browser import existing_browser


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--require-browser", action="store_true")
    args = parser.parse_args()
    browser = existing_browser()
    node = shutil.which("node")
    required = args.require_browser or os.environ.get("GITHUB_ACTIONS") == "true"
    if not browser or not node:
        print("BM012 native Chrome checks unavailable: no working Chrome/Chromium or Node.",
              file=sys.stderr)
        return 1 if required else 0
    executable, version = browser
    print(f"BM012 native dashboard browser: {version}", flush=True)
    with tempfile.TemporaryDirectory(prefix="barometer-report-browser-") as temp:
        root = Path(temp)
        conf = hub_config(root / "hub.conf")
        with dashboard(str(args.binary.resolve()), os.environ, conf, root / "hub") as port:
            now = int(time.time())
            for machine, token, dbm, quality, latency in (
                (WEAK, TOKEN_A, -83, 25, 23900), (HEALTHY, TOKEN_B, -51, 70, 11300),
            ):
                report = (f"v1\t{machine}\t1\t0\n{now}\tsample\ttcp\t{latency}\t0\t-\t-\n"
                          f"{now}\tsample\twifi\t-\t0\t{dbm}\t{quality}\n")
                assert request(port, "POST", REPORT, token=token, text=report)[0] == 200
            runner = Path(__file__).parent / "report_dashboard_browser.mjs"
            destination = str(args.screenshots.resolve()) if args.screenshots else ""
            subprocess.run([node, str(runner), executable, str(port), str(root / "profile"),
                            destination], check=True, timeout=55)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
