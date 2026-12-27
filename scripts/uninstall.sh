#!/bin/sh
# Remove the Barometer systemd user service and binary for the current
# user. No sudo is used. History and config files are kept.
set -eu

if [ -z "${HOME:-}" ]; then
    printf '%s\n' 'uninstall.sh: HOME is not set' >&2
    exit 1
fi

bin_dir=$HOME/.local/bin
unit_dir=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user

if command -v systemctl >/dev/null 2>&1; then
    systemctl --user disable --now barometer.service >/dev/null 2>&1 || true
fi
rm -f "$unit_dir/barometer.service"
rm -f "$bin_dir/barometer"
if command -v systemctl >/dev/null 2>&1; then
    systemctl --user daemon-reload >/dev/null 2>&1 || true
fi

printf '%s\n' "removed $unit_dir/barometer.service"
printf '%s\n' "removed $bin_dir/barometer"
printf '%s\n' 'history and config files were kept'
