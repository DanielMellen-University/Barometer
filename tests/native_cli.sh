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
grep -Fx 'No probes run unless a target is explicitly selected.' "$tmp/help"
grep -Fx '  barometer wifi [IFACE]' "$tmp/help"
grep -Fx '  barometer history [--data-dir DIR] record AT TARGET METHOD VALUE...' "$tmp/help"
grep -Fx '  barometer config [--config PATH]' "$tmp/help"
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

# Invalid wifi arguments exit before any host wireless read. The live
# command itself is not run here; parser tests use synthetic fixtures only.
wifi_bad_args() {
    rc=0
    "$exe" "$@" > "$tmp/out" 2> "$tmp/err" || rc=$?
    test "$rc" -eq 2
    test ! -s "$tmp/out"
    printf '%s\n' 'Invalid wifi arguments. Run barometer --help.' > "$tmp/want"
    cmp "$tmp/want" "$tmp/err"
}

wifi_bad_args wifi --debug
wifi_bad_args wifi 'radio/escape'
wifi_bad_args wifi laboradio0 extra
printf '%s\n' 'native barometer invalid wifi arguments: passed'


history_bad_args() {
    rc=0
    "$exe" "$@" > "$tmp/out" 2> "$tmp/err" || rc=$?
    test "$rc" -eq 2
    test ! -s "$tmp/out"
    printf '%s\n' 'Invalid history arguments. Run barometer --help.' > "$tmp/want"
    cmp "$tmp/want" "$tmp/err"
}

history_bad_args history
history_bad_args history --data-dir relative query 0 3600
history_bad_args history record 0 ../outside tcp 1
history_bad_args history query 3600 3600
printf '%s\n' 'native barometer invalid history arguments: passed'

# Defaults print with no config file and create nothing. The router
# line may name the read-only default route, so only stable lines match.
XDG_CONFIG_HOME="$tmp/empty-home/.config" "$exe" config > "$tmp/out" 2> "$tmp/err"
test ! -s "$tmp/err"
grep -Fx 'targets=none' "$tmp/out"
grep -Fx 'interval_seconds=15' "$tmp/out"
grep -Fx 'dashboard_address=127.0.0.1' "$tmp/out"
printf '%s\n' 'native barometer config defaults: passed'

test -z "$(find "$HOME" "$PWD" -mindepth 1 -print -quit)"
printf '%s\n' 'native barometer outside checkout without local files: passed'
