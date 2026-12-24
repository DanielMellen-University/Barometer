#!/bin/sh
set -eu

tmp=$(mktemp -d "${TMPDIR:-/tmp}/barometer-installer-guard.XXXXXX")
trap 'rm -rf -- "$tmp"' 0
trap 'exit 1' HUP INT TERM
export TMPDIR="$tmp" INSTALLER_TRACE="$tmp/executed"
cat > "$tmp/curl" <<'STUB'
#!/bin/sh
set -eu
out=
while [ "$#" -gt 0 ]; do
    case "$1" in
        -o) out=$2; shift ;;
    esac
    shift
done
test -n "$out"
# A simulated bad download must never be executed as a shell script.
printf '%s\n' '#!/bin/sh' 'printf executed > "$INSTALLER_TRACE"' > "$out"
STUB
chmod u+x "$tmp/curl"
rc=0
PATH="$tmp:$PATH" sh scripts/install-blood-linux.sh "$tmp/output" > "$tmp/log" 2>&1 || rc=$?
test "$rc" -ne 0
grep -Fx 'install.sh: FAILED' "$tmp/log"
test ! -e "$INSTALLER_TRACE"
test ! -e "$tmp/output"
printf '%s\n' 'tampered toolchain installer rejected before execution: passed'
