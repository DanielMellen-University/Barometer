#!/usr/bin/env python3
"""Run the fixture preview in an existing Chrome or Chromium, without installing one."""

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from dashboard_scenarios import dashboard_scenario
from dashboard_server import fixture_dashboard


def existing_browser():
    configured = os.environ.get("CHROME_BIN")
    names = [configured] if configured else [
        "google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
    ]
    for name in names:
        executable = shutil.which(name)
        if executable is None:
            continue
        version = subprocess.run([executable, "--version"], capture_output=True,
                                 text=True, timeout=8, check=False)
        if version.returncode == 0 and re.search(r"(Chrome|Chromium) \d+", version.stdout):
            return executable, version.stdout.strip()
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-browser", action="store_true")
    parser.add_argument("--screenshots", type=Path, help="optional local screenshot directory")
    args = parser.parse_args()
    required = args.require_browser or os.environ.get("GITHUB_ACTIONS") == "true"
    browser = existing_browser()
    node = shutil.which("node")
    if not browser or not node:
        print("BM012 browser checks unavailable: no working preinstalled Chrome/Chromium or Node.",
              file=sys.stderr)
        return 1 if required else 0

    executable, version = browser
    print(f"BM012 actual browser: {version}", flush=True)
    served = []

    def supply(name):
        served.append(name)
        step = len(served)
        if step == 2:
            return None  # Whole request unavailable, not offline feedback from either host.
        if step == 4:
            earlier = dashboard_scenario("healthy")
            earlier["fixture_now_ms"] -= 1000
            return earlier
        return dashboard_scenario({3: "healthy", 5: "unaligned", 6: "empty"}.get(step, name))

    test = Path(__file__).resolve().parents[1] / "dashboard_fixture_browser.mjs"
    dest = str(args.screenshots.resolve()) if args.screenshots else ""
    with tempfile.TemporaryDirectory(prefix="bm012-browser-") as profile:
        with fixture_dashboard(supply) as port:
            subprocess.run([node, str(test), executable, str(port), profile, dest], check=True, timeout=55)
    if served != ["comparison"] * 6:
        raise AssertionError(f"unexpected requests in browser fixture: {served!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
