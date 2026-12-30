#!/bin/sh
# Materialize the pinned Blood package exports and compiler provenance receipts
# into a *new* caller-selected cache. This script never fetches packages.
set -eu

if [ "$#" -ne 1 ] || [ -z "$1" ]; then
    printf '%s\n' 'usage: sh scripts/prepare-http-cache.sh NEW-CACHE-DIRECTORY' >&2
    exit 2
fi
case "$1" in /*) ;; *) printf '%s\n' 'cache path must be absolute' >&2; exit 2 ;; esac
root=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd -P)
vendor="$root/vendor/blood-http-0.0.21"
tmp=$(mktemp -d "${TMPDIR:-/tmp}/barometer-http.XXXXXX")
trap 'rm -rf -- "$tmp"' 0
trap 'exit 1' HUP INT TERM
# The hash authenticates the entire archive before tar processes any entry.
# The package resolver independently verifies the staged exports and receipts.
cat "$vendor"/cache.tar.gz.[0-9][0-9] > "$tmp/cache.tar.gz"
printf '%s  %s\n' b246603e9db5bfddf78a1ec8487dc97199a8313bd1f183a10368f38b895e5a89 "$tmp/cache.tar.gz" | sha256sum -c --status -
mkdir -m 700 -- "$1"
tar --no-same-owner --no-same-permissions -xzf "$tmp/cache.tar.gz" -C "$1"
