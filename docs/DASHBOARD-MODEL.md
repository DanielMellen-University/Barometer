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

The embedded /, /dashboard.css and /dashboard.js have no external assets.
The browser dashboard needs no build step, framework, or internet access.

The map shows configured slots, not a discovered route. "This machine" is the
source, followed by the configured router and internet or DNS slots. Labels
remain opaque. Good and slow use the latest fresh latency (slow starts at
30 ms for the router, 100 ms for a host and 250 ms for DNS); lossy means at
least 5% recent loss or a lost latest sample. Down requires at least two
available recent samples and all of them lost, including the latest reading.
Recent means five configured intervals, bounded to 2–30 minutes. Unknown
covers stale, absent or unmeasured values; a stale reading is older than the
greater of 60 seconds and three sampling intervals. A truncated recent scan
is not used to conclude a slot is down.

Choose hour, day, or week and select the reachability or DNS slot. The charts
display latency, loss, jitter, DNS time and Wi-Fi signal if configured.
Jitter is the absolute change between adjacent comparable stored latency
values: with archived buckets it compares bucket averages, not raw packets.
Changes in method or resolution and gaps in samples interrupt the trace.
Open a chart's Readings menu for its numerical values and measurement
methods. For a range that exceeds the server's limit, the browser looks in
up to seven older time slices over the selected range. It reads a separate
recent slice and narrows it at most twice if that slice is also capped, so
an early historical value is not shown as the latest. A capped or
unavailable portion produces a partial-history notice. If the newest slice
cannot be verified, the chart says so rather than calling an older value
current. Dense results display up to 256 selected real readings per chart,
preserving recent readings and older extrema without filling unmeasured gaps.

The browser refreshes its recent readings about every six seconds while
visible, without overlapping refreshes. Older slices refresh about once a
minute, or immediately when the chart selection changes or you use Refresh
now. A refresh never asks Barometer to make new measurements. The method label distinguishes recorded TCP from ICMP ping
without guessing the reason for fallback.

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

## Recent diagnoses

The separate diagnosis panel defaults to the last hour. You can narrow it
to 30 or 10 minutes without changing the chart range. It uses its own
refresh cycle and cancels obsolete requests when a selection changes or
the page becomes hidden. The latest eight returned entries are shown.
If a refresh fails, any previous entries are marked as previous rather
than presented as fresh.

`GET /api/diagnoses?from=60&until=120` accepts exactly two canonical UTC
epoch-second fields, inclusive start and exclusive end, up to one hour.
It uses only stored raw rows, keeping equal timestamps together. Raw
lookbehind extends up to twice the configured cadence for preceding state,
but it does not add observations to the selected interval. An hour with
only compacted storage cannot establish a diagnosis from averages.
Corrupt or torn raw pages, limits of 4 MiB, 4,096 samples including context,
128 events, or 256 confirmed lag starts fail the response as a whole.
A missing or empty raw partition breaks continuity, even when the
nearest observations are inside the sampling gap limit. This also applies
to missing or compacted lookbehind, which cannot establish prior state.
The endpoint has the same loopback Host and no-store policy as the charts.

The response contains `from_s`, `until_s`, `events`, and `coverage`.
Events contain the first and last actual observation times (not a recovery
time), measurement count by round, observed kind, likely cause, a plain
description with measured numbers, and affected slots. Slot identities are
the configured numeric IDs and kinds, with a separate Wi-Fi category
and null ID. Older unmatched identities remain anonymous; a likely
source is not used to assign affected slots. Weak Wi-Fi, DNS failure,
probe loss and outage are not counted as lag.

Coverage includes the slot's observed range and count, a cadence
continuity flag, confirmed lag-start times and a nullable lag count.
A start requires a genuine slow observation in a lag round following a
timely measured normal observation for the same slot. Cause changes
and contiguous slow rounds do not create another start; loss or missing
context does not prove a new start. A lag count is null when left-edge,
cadence, right-edge or lost-sample evidence cannot support a complete
count. Confirmed starts can still exist within an incomplete interval.
Wi-Fi has no lag count. These are observations, not proof of the user's
activity or a guarantee about an unmeasured gap.

## Offline build and verification

`sh scripts/verify.sh` runs the native build and synthetic ephemeral-port tests
with Blood 0.0.21. When Node is available it also tests the exact served
JavaScript helpers; CI requires that check. The committed archive contains
only the four pinned package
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

## Patterns over time

Select a configured target or Wi-Fi, a 7-, 14- or 30-day lookback, and
daily or weekly grouping. Dates and Monday-start weeks use the
browser's local time, including actual offset changes. The first and
last displayed group can cover only part of a date or week. Refresh
summaries separately from the frequently refreshed recent readings.

The read-only endpoint is
`/api/summaries?from=...&until=...&target=...&offset=...`. The range
is half-open, aligned to whole UTC minutes, and limited to 30 days.
Targets are the existing small configured slot IDs; `0` means Wi-Fi
when enabled. `offset` is signed minutes east of UTC at the range
start. An optional `changes` field lists up to four chronological
`utc_minute_seconds:minutes_east` pairs, separated by commas.
Entries and offsets are canonical decimal numbers, not path or
target strings. The response contains no stored names.

Latency and DNS means use successful sample counts, not loss treated
as zero. Loss uses actual attempts and the worst observed local hour
retains its denominator. Signal and radio quality use their separate
measurement counts. A displayed gap, an older archive with no radio
extrema, or incomplete lag continuity is unknown. Confirmed lag
starts can still be shown as a lower bound. Measured minute coverage
does not mean the network was continuously healthy. A Wi-Fi pattern
requires at least three days with comparable readings from the same
stored interface and cannot identify a cause. Stored summaries remain
available after raw compaction through the independent 30-day daily
archive described in [history storage](history-format.md).

## Machine comparison in hub mode

A [hub configuration](CONFIG.md#multi-machine-reporting-loopback-only)
starts the same foreground `barometer dashboard` command and serves the
combined view directly at its printed numeric loopback address. A scoped
`POST /api/report/v1` accepts a canonical measurement round only when the
machine-specific token matches. The round has an exact durable sequence;
a retry of the last identical round gets the same acknowledgment and does
not move its original receipt time. Per-machine stored windows retain
the last 128 reports. Tokens, network target names and Wi-Fi interface
identifiers are never included in the dashboard projection.

The machine picker switches between the combined view and a single
machine without changing the latency scale. The chart uses the hub's
actual receipt time; it does not substitute it for reported collection
time. Lack of a recent receipt, missing radio evidence, disabled radio
reads and stale measurements have separate states. A weak-versus-healthy
comparison needs recent, valid dBm from both machines. Latency, loss,
and an unnormalized driver link score cannot classify Wi-Fi; the score
is displayed as recorded, not as a percentage. The hub uses a receipt
window of five configured intervals, clamped to two to 30 minutes.
Receipt recency describes incoming nonempty measurement reports, not the
machine or agent process being online. A running reporter with no samples
does not send a heartbeat. On wall-clock rollback, receipt ages and
recent Wi-Fi comparisons are withheld while they are uncertain.
