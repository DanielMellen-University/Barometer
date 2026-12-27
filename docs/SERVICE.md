# systemd user service

`barometer.service` runs `barometer agent` as a systemd user service.
It is wanted by `default.target` and restarts on failure.

```sh
sh scripts/verify.sh
sh scripts/install.sh
systemctl --user start barometer.service
journalctl --user -u barometer.service
```

`scripts/install.sh` copies the binary to `~/.local/bin/barometer` and
the unit to `$XDG_CONFIG_HOME/systemd/user/barometer.service`, or
`~/.config/systemd/user/barometer.service` when `XDG_CONFIG_HOME` is
unset. It then runs `systemctl --user daemon-reload` and
`systemctl --user enable barometer.service`. It does not start the
service. Set `BAROMETER_BIN` to install a binary from another path;
otherwise `build/barometer` is used.

```sh
sh scripts/uninstall.sh
```

`scripts/uninstall.sh` disables and stops the unit, removes the unit
file and the installed binary, and reloads the user manager. History
and config files are kept.

Neither script uses sudo or touches system units. The unit reads the
user config at `~/.config/barometer/config`, so put the destinations to
monitor there before starting the service.

To keep the service running while logged out, enable lingering for the
user with `loginctl enable-linger`.
