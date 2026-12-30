# Read-only dashboard and HTTP API

Run `./build/barometer dashboard` and open the printed address. The foreground
server defaults to `http://127.0.0.1:8765/`; `dashboard_address` and
`dashboard_port` in the selected config change the loopback address and port.
`--ephemeral` asks the OS to choose a loopback port. Ctrl-C or SIGTERM stops the
server. The command neither installs a service nor starts the background agent,
probes a target, resolves a DNS name, invokes Wi-Fi collection, or writes history.
The dashboard serves plain HTTP on IPv4 loopback only. It is not a LAN, TLS, or
remote service; do not expose it through a proxy or tunnel.

`--config PATH` chooses an app config; the same app-owned default path is used
when it is omitted. `--data-dir DIR` chooses an absolute, normalized app-owned
history directory. Otherwise the configured relative `data_folder` is resolved
under `XDG_DATA_HOME` or the home data directory. Missing history is empty and
is not created. Do not use a folder controlled by another writer.

## Read-only routes

The embedded `/`, `/dashboard.css` and `/dashboard.js` have no external assets.
The HTML shows stored status and configuration without a separate dependency.

| GET | Response |
| --- | --- |
| `/api/status` | Each configured slot's ID, kind and newest raw sample from the last 24 hours, or `null`. The most recently stored sample wins timestamp ties. |
| `/api/history?target=1&from=60&until=120` | Probe readings for one known configured slot in a half-open UTC epoch-second range. |
| `/api/wifi?from=60&until=120` | Numeric Wi-Fi readings over the same kind of range, without network or adapter IDs. |
| `/api/method` | The newest recorded ICMP or TCP method across reachability slots and a plain explanation. TCP alone does not show why ICMP was not used. |
| `/api/config` | Timing, retention, configured target and DNS counts, and Wi-Fi enabled status. No paths, addresses or names. |

Target ID allocation follows the router slot (when enabled), endpoint slots,
and DNS slots in config order, beginning at 1. An unset router may have history
from the agent's automatic selection; it does not make the dashboard do route
discovery. IDs identify the current configuration, not persistent identities.

A series response contains `rows` and `truncated`. Each row has `at_s`, `span_s`,
`method`, `samples`, `losses`, `latency_us`, `signal_dbm`, and `quality_pct`.
`span_s` is `0` for raw samples and `60` or `3600` for an archived bucket.
Archived numeric fields are weighted sample means, with `null` for missing
values. A successful zero latency is not missing. The requested range includes
`from`, excludes `until`, and is limited to 90 days. Only complete archived
buckets inside the range are included, using one stored tier per partition.
The server returns at most 256 matching rows and reads at most 8 MiB of chosen
partition data for a request; `truncated` reports that either bound stopped the
scan. Narrow or advance the requested interval for additional rows.

Malformed query fields return JSON errors with `code` and `message`: `400`, unknown slots `404`, and inaccessible
or malformed selected history `503`. The service continues accepting requests.
Replies are not cached. The Host header must match the loopback address and
port (or the matching `localhost` alias for `127.0.0.1`).

## Offline build and verification

`sh scripts/verify.sh` runs the native build and synthetic ephemeral-port tests
with Blood 0.0.21. The committed archive contains only the four pinned package
exports and their compiler-generated provenance receipts. The script validates
the archive checksum and verifies the lock offline in a new local cache. It
never fetches packages during verification. The upstream exact source commit is
`37743b769c9addf5c6ed0357caede6d6e8979992`; the cache fragments and upstream
license notices are in `vendor/blood-http-0.0.21/`.

For an individual compiler command, create and select a new local cache first:

```sh
cache=$(mktemp -d)
sh scripts/prepare-http-cache.sh "$cache/pkgs"
export BLOOD_PKG_CACHE="$cache/pkgs" BLOOD_OFFLINE=1 BLOOD_TOOLCHAIN_AUTO=0 BLOOD_CALLS=off
blood pkg fetch --offline
blood build barometer.main -o build/barometer
```
