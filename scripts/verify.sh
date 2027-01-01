#!/bin/sh
set -eu

root=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd -P)
cd "$root"

export BLOOD_TOOLCHAIN_AUTO=0 BLOOD_OFFLINE=1 BLOOD_CALLS=off
if ! version=$(blood --version); then
    printf '%s\n' 'Blood 0.0.21 is required; see README.md.' >&2
    exit 2
fi
case "$version" in
    'blood 0.0.21'|'blood 0.0.21 '*) ;;
    *)
        printf '%s\n' 'Blood 0.0.21 is required; see README.md.' >&2
        exit 2 ;;
esac

mkdir -p build
cache_dir=$(mktemp -d "${TMPDIR:-/tmp}/barometer-verify.XXXXXX")
trap 'rm -rf -- "$cache_dir"' 0
trap 'exit 1' HUP INT TERM
sh scripts/prepare-http-cache.sh "$cache_dir/pkgs"
export BLOOD_PKG_CACHE="$cache_dir/pkgs"
blood pkg fetch --offline
blood check
blood lint
BLOOD_NO_VERDICT_CACHE=1 blood test --engine native
blood build barometer.main -o build/barometer
sh tests/native_cli.sh build/barometer

sh tests/toolchain_guard.sh
sh tests/installer_guard.sh
sh tests/version_manifest.sh build/barometer
python3 tests/probe_cli.py build/barometer
python3 tests/ping_cli.py build/barometer
python3 tests/history_cli.py build/barometer
python3 tests/config_cli.py build/barometer
python3 tests/agent_cli.py build/barometer
python3 tests/service_scripts.py build/barometer
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests/bm012_fixture -v
if command -v node >/dev/null 2>&1; then
    node --test tests/dashboard_fixture_request.mjs tests/dashboard_fixture_snapshot.mjs \
        tests/dashboard_fixture_status.mjs tests/dashboard_fixture_timeline.mjs
fi
PYTHONDONTWRITEBYTECODE=1 python3 tests/bm012_fixture/dashboard_fixture_browser.py
python3 tests/dashboard_cli.py build/barometer
