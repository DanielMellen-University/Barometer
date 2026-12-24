#!/bin/sh
# Exercise the built program, not an interpreter stub.
set -eu

if [ "$#" -ne 1 ] || [ ! -x "$1" ]; then
    printf '%s\n' 'usage: sh tests/native_cli.sh PATH-TO-BAROMETER' >&2
    exit 2
fi
exe_dir=$(CDPATH='' cd -- "$(dirname -- "$1")" && pwd -P)
exe="$exe_dir/$(basename -- "$1")"
tmp=$(mktemp -d "${TMPDIR:-/tmp}/barometer-cli.XXXXXX")
trap 'rm -rf -- "$tmp"' 0
trap 'exit 1' HUP INT TERM

# The compiled CLI must run without a project checkout or configuration.
mkdir "$tmp/empty-home" "$tmp/empty-cwd"
export HOME="$tmp/empty-home"
cd "$tmp/empty-cwd"

"$exe" --version > "$tmp/out" 2> "$tmp/err"
printf 'barometer 0.1.0-dev (Blood 0.0.21)\n' > "$tmp/want"
cmp "$tmp/want" "$tmp/out"
test ! -s "$tmp/err"
printf '%s\n' 'native barometer version: passed'

"$exe" --help > "$tmp/help" 2> "$tmp/err"
test ! -s "$tmp/err"
grep -Fx 'Usage: barometer [--help | --version]' "$tmp/help"
grep -Fx 'This scaffold does not measure or collect network data.' "$tmp/help"
"$exe" > "$tmp/out" 2> "$tmp/err"
cmp "$tmp/help" "$tmp/out"
test ! -s "$tmp/err"
"$exe" -h > "$tmp/out" 2> "$tmp/err"
cmp "$tmp/help" "$tmp/out"
test ! -s "$tmp/err"
printf '%s\n' 'native barometer help/default: passed'

bad_args() {
    rc=0
    "$exe" "$@" > "$tmp/out" 2> "$tmp/err" || rc=$?
    test "$rc" -eq 2
    test ! -s "$tmp/out"
    printf '%s\n' 'Unsupported arguments. Run barometer --help.' > "$tmp/want"
    cmp "$tmp/want" "$tmp/err"
}

bad_args --unknown
bad_args --vers
bad_args --help --version
bad_args --version extra
bad_args ''
bad_args 'not a command'
printf '%s\n' 'native barometer invalid arguments: passed'


test -z "$(find "$HOME" "$PWD" -mindepth 1 -print -quit)"
printf '%s\n' 'native barometer outside checkout without local files: passed'
