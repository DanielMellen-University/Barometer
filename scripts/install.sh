#!/bin/sh
# Install Barometer and its systemd user service for the current user.
# No sudo is used. Set BAROMETER_BIN to choose the binary to install;
# otherwise build/barometer next to this script is used.
set -eu

root=$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd -P)
binary=${BAROMETER_BIN:-$root/build/barometer}

if [ -z "${HOME:-}" ]; then
    printf '%s\n' 'install.sh: HOME is not set' >&2
    exit 1
fi
if [ ! -f "$binary" ] || [ ! -x "$binary" ]; then
    printf '%s\n' "install.sh: binary not found or not executable: $binary" >&2
    exit 1
fi
if [ ! -f "$root/barometer.service" ]; then
    printf '%s\n' 'install.sh: barometer.service is missing' >&2
    exit 1
fi

bin_dir=$HOME/.local/bin
unit_dir=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user

mkdir -p "$bin_dir" "$unit_dir"
install -m 755 "$binary" "$bin_dir/barometer"
install -m 644 "$root/barometer.service" "$unit_dir/barometer.service"

systemctl --user daemon-reload
systemctl --user enable barometer.service

printf '%s\n' "installed $bin_dir/barometer"
printf '%s\n' "installed $unit_dir/barometer.service"
printf '%s\n' 'enabled barometer.service for the current user'
printf '%s\n' 'start it now with: systemctl --user start barometer.service'
