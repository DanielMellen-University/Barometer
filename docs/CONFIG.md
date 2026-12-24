# Barometer configuration proposal

This document describes the pure parser and canonical renderer. Neither is wired into the running program. This change reads no config file, environment variable, host route or system setting. It does not start a probe, create a data folder, or bind a dashboard.

The planned config location is `$XDG_CONFIG_HOME/barometer/config` when `XDG_CONFIG_HOME` is set, otherwise `~/.config/barometer/config`. Default-path lookup, file loading, default-route discovery, `--config PATH`, and a command that prints the config in use are pending explicit approval and future wiring. The example below is a synthetic fixture, not an operational config.

## Text format

Use one case-sensitive `key=value` setting per line. Surrounding whitespace is allowed. Blank lines and lines whose first non-space character is `#` are ignored; no inline comments, quoting, substitution, or escaping. Unknown or duplicate keys and invalid values reject the whole input at their physical line number. Parser diagnostics do not repeat raw rejected text. Maximum input is 8,192 bytes, 128 physical lines, and 512 bytes per line.

| Key | Accepted value | Default |
| --- | --- | --- |
| `router` | One explicit IPv4 unicast address, or `none`. No implicit route lookup. | `none` |
| `targets` | Comma-separated distinct IPv4 unicast `address:port` pairs with ports 1–65,535, or `none`. | `none` |
| `dns_names` | Comma-separated distinct ordinary ASCII DNS names, or `none`. Names are lowercased and must not end in a dot. | `none` |
| `interval_seconds` | Whole seconds, 1–3,600. | `15` |
| `timeout_ms` | Whole milliseconds, 1–2,000 and no longer than the interval. | `500` |
| `retention_days` | Whole days, 1–365. | `14` |
| `data_folder` | Literal relative folder label, up to 128 bytes and eight slash-separated nonempty segments. Each segment starts with an ASCII letter or digit, has at most 32 bytes, and may otherwise contain letters, digits, `-`, `_`, or `.`. Paths are not resolved or checked on disk. | `barometer` |
| `dashboard_address` | Literal IPv4 loopback unicast address only. | `127.0.0.1` |
| `dashboard_port` | Whole port number, 1,024–65,535. | `8765` |

The total of explicit router, endpoint, and DNS entries cannot exceed four. Neither wildcard, multicast, broadcast, CIDR, nor port ranges are accepted as destinations. No credentials or secrets are supported.

```text
# Synthetic example only
router=none
targets=192.0.2.4:443,198.51.100.7:80
dns_names=resolver.fixture.invalid
interval_seconds=15
timeout_ms=500
retention_days=14
data_folder=barometer/history
dashboard_address=127.0.0.1
dashboard_port=8765
```

The renderer emits canonical `key=value` lines from validated values, with stable key order and explicit `none` values. It drops comments, original text and unknown data; it returns text without printing or storing it.
