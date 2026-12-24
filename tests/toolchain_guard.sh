#!/bin/sh
set -eu

tmp=$(mktemp -d "${TMPDIR:-/tmp}/barometer-pin.XXXXXX")
trap 'rm -rf -- "$tmp"' 0
trap 'exit 1' HUP INT TERM
export GUARD_TRACE="$tmp/calls"
cat > "$tmp/blood" <<'STUB'
#!/bin/sh
printf '%s\n' "$*" >> "$GUARD_TRACE"
if [ "$1" = '--version' ]; then
    printf '%s\n' 'blood 0.0.210'
    exit 0
fi
exit 99
STUB
chmod u+x "$tmp/blood"
rc=0
PATH="$tmp:$PATH" sh scripts/verify.sh > "$tmp/out" 2> "$tmp/err" || rc=$?
test "$rc" -eq 2
test ! -s "$tmp/out"
test "$(cat "$GUARD_TRACE")" = '--version'
grep -Fx 'Blood 0.0.21 is required; see README.md.' "$tmp/err"
printf '%s\n' 'wrong compiler is rejected before building: passed'
