# Barometer configuration

Print the configuration in use with either form:

```text
barometer config [--config PATH]
barometer --config PATH
```

With `--config PATH`, Barometer reads exactly that one selected file,
read-only. Without it, Barometer reads the default app-owned file when
present: `$XDG_CONFIG_HOME/barometer/config` when `XDG_CONFIG_HOME` is
an absolute path, otherwise `~/.config/barometer/config`. When the
default file is absent, built-in defaults apply and nothing is created.
An explicit `--config` file that is missing, a directory, a symlink or
unreadable exits 4 with no fallback. A present file that does not parse
exits 2 and names the physical line number. The printout starts with a
`# source:` comment naming the file, or the defaults, followed by the
canonical settings. Printing the config starts no probe, listener,
service or history write. The agent and dashboard also read the selected config.

## Text format

Use one case-sensitive `key=value` setting per line. Surrounding
whitespace is allowed. Blank lines and lines whose first non-space
character is `#` are ignored; no inline comments, quoting,
substitution, or escaping. Unknown or duplicate keys and invalid values
reject the whole file at their physical line number, and diagnostics do
not repeat the rejected text. Maximum input is 8,192 bytes, 128
physical lines, and 512 bytes per line.

| Key | Accepted value | Default |
| --- | --- | --- |
| `router` | One explicit IPv4 unicast address, `none` to disable, or omit the key to use the default route. | default route |
| `targets` | Comma-separated distinct IPv4 unicast `address:port` pairs with ports 1 to 65,535, or `none`. These are the internet hosts to probe. | `none` |
| `dns_names` | Comma-separated distinct ordinary ASCII DNS names, or `none`. Names are lowercased and must not end in a dot. | `none` |
| `interval_seconds` | Whole seconds, 1 to 3,600. | `15` |
| `timeout_ms` | Whole milliseconds, 1 to 2,000 and no longer than the interval. | `500` |
| `retention_days` | Whole days, 1 to 365. | `14` |
| `data_folder` | Literal relative folder label, up to 128 bytes and eight slash-separated nonempty segments. Each segment starts with an ASCII letter or digit, has at most 32 bytes, and may otherwise contain letters, digits, `-`, `_`, or `.`. | `barometer` |
| `dashboard_address` | Literal IPv4 loopback unicast address only. | `127.0.0.1` |
| `router_tcp_port` | Whole port number, 1 to 65,535, used for the router's TCP fallback when ICMP is not allowed. | `80` |
| `wifi_interface` | One Linux interface name, or `none` to skip the Wi-Fi read. The agent reads Wi-Fi stats from this interface, or from the first wireless row when unset. | first wireless row |
| `dashboard_port` | Whole port number, 1,024 to 65,535. | `8765` |

In standalone mode, when `router` is omitted, the router is found from the default route by
reading the kernel route table at `/proc/net/route`, read-only, and
taking the lowest-metric default gateway. Nothing is probed to find it.
If there is no default route, the router stays `none`. An explicit
`router=none` always disables the router and skips route discovery, and
an explicit address is never replaced. Discovery also stays off when
the target and DNS entries already fill the destination budget below.

The total of router, target, and DNS entries cannot exceed four.
Wildcard, multicast, broadcast, CIDR, and port ranges are not accepted
as destinations. Reporting credentials are accepted only in the opt-in roles below.

```text
# Example only; replace the documentation addresses with your own.
targets=192.0.2.4:443,198.51.100.7:80
dns_names=resolver.example.invalid
interval_seconds=15
timeout_ms=500
retention_days=14
data_folder=barometer/history
dashboard_address=127.0.0.1
dashboard_port=8765
```

The printed canonical form uses stable key order and explicit `none`
values, drops comments and original text, and parses back as a config
file in standalone mode. In the reporter and hub roles the printout intentionally omits credentials, so it is not a complete runnable config. Tests use synthetic fixture files in temporary folders only.

## Multi-machine reporting (loopback only)

Default operation is unchanged if `report_role` is omitted or explicitly
set to `standalone`. In standalone mode no report keys are allowed.

| Role | Command | Role-specific settings |
| --- | --- | --- |
| `standalone` | `barometer agent` or `barometer dashboard` | None. Dashboard is read-only. |
| `reporter` | `barometer agent` | `report_machine`, `report_address`, `report_port` and `report_token` are required. No peer list. |
| `hub` | `barometer dashboard` | `report_peers` is required. No reporter identity, destination or token fields. |

Machine IDs are 1–32 lowercase ASCII letters, digits or internal hyphens.
The hub list contains up to eight comma-separated `machine:token` entries,
with both identity and credential distinct. The full line is still limited to 512 bytes. Credentials are 16–128 ASCII
letters, digits, underscores or hyphens. The config output and dashboard
do not show them. Never commit or reuse credentials; examples and automated
tests use disposable synthetic strings only.

`report_address` accepts numeric IPv4 loopback only, and `report_port` is a
nonzero TCP port. Hub uses the ordinary loopback dashboard bind and honors
`--ephemeral`; the printed address includes the assigned port. Neither
reporting role discovers a default router automatically. This phase does
not support live LAN activation, DNS destinations for reporting, TLS or
redirects. It is intended for synthetic fixtures and isolated local stores.
The reporter uses the agent's normal configured collection; for synthetic
checks, explicitly disable the router, leave targets/DNS unset, and use an
isolated generated `--wifi-fixture` rather than reading host Wi-Fi.
