# Barometer CLI contract

Barometer does not probe anything by default. `barometer`, `barometer --help`, and `barometer -h` print usage. `barometer --version` prints the Barometer and pinned Blood versions.

```text
barometer probe tcp IPV4 PORT TIMEOUT_MS [COUNT]
barometer probe udp IPV4 PORT TIMEOUT_MS [COUNT]
barometer probe dns NAME TIMEOUT_MS [COUNT]
```

Choose a destination you own or are authorized to monitor. TCP and UDP each take one numeric IPv4 unicast address and port 1–65535. There is no hostname fallback, range, broadcast or discovery mode. TCP times the connection handshake and immediately closes it. UDP sends one `barometer-probe-v1` datagram per attempt and requires exactly that payload back from the selected endpoint. UDP needs an existing echo responder you control; Barometer does not start one.

DNS takes one ASCII hostname and times the operating system’s resolver in a supervised child of the same Linux executable. This includes tool overhead and a cache or host-file result; it is not a measurement of any specific upstream server. The child deadline has no fallback that could continue unbounded.

A timeout must be 1–2,000 ms. A missing count means one attempt. Counts of 2–4 repeat only the same selected target, with 100 ms between completed rounds. A one-shot success reports `latency_ms` and exits 0; a timeout exits 3; another measurement failure exits 4. Invalid arguments exit 2 before network I/O. A window exits 0 if at least one sample succeeded, 3 if every attempt timed out, or 4 if it had no successes and any other failure.

A repeated window reports attempted, successful and lost counts; loss percentage; and the minimum, mean, and maximum successful latency. Jitter is the mean absolute gap between consecutive successful latencies in acquisition order, ignoring lost attempts. Missing latency and jitter are `n/a`, not fake zeros. The internal round runner accepts at most four explicit requests and keeps results in input order.

Probes and their bounded repeats are foreground only and store nothing by themselves. The background agent is described in the agent guide. Probes do not capture network traffic or run a dashboard.

## Unprivileged ping and TCP fallback

```text
barometer probe ping IPV4 TCP_FALLBACK_PORT TIMEOUT_MS [COUNT]
```

This mode takes one explicit IPv4 unicast destination and requires its TCP fallback port even if ICMP is available. Choose a destination and service you are authorized to monitor. The IPv4 ping socket is an ordinary Linux datagram socket, never a raw socket. It sends one fixed-size echo per attempt and checks the expected peer, request identifier, sequence, nonce and checksum before reporting a round-trip time. It does not activate other ping destinations or packet types.

The kernel’s permission decision is authoritative. Barometer reads the local `ping_group_range` only as an advisory hint and does not modify it. If the socket cannot be created because permission or protocol is unavailable, it prints `ICMP unavailable; TCP fallback` on standard error and measures a TCP handshake on the selected peer and port instead. An administrator can review the host’s policy if needed. No fallback occurs for an ICMP timeout, reply rejection or another measurement failure.

Each ping observation retains `method=icmp` or `method=tcp`. A window uses one method and prints that label with its summary, so TCP connection latency is never presented as ICMP latency. The ordinary timeout, count, retry-free pacing, and exit-code rules above apply; the runtime checks require no privileges. Tests use fixed saved packets, synthetic policy values and owned loopback only. The live ICMP check runs only when the ordinary account is already allowed by the kernel.

## Local Wi-Fi status

```text
barometer wifi [IFACE]
```

This explicit command reads only the fixed `/proc/net/wireless` file. With no interface argument it reports the first valid wireless row; with one literal interface name it reports that interface only and never falls back to a different radio. The report carries the interface name, the driver's raw link quality, and a signal level in dBm when the kernel value is unambiguous. A header-only or absent wireless table prints `wired or no Wi-Fi` and exits 0. An unavailable requested interface or unreadable metrics print a short unavailable line and exit 4. Invalid arguments exit 2 before any host read.

When a wireless row is found, Barometer may supplement it by running `iw dev IFACE link` from the fixed `/usr/sbin/iw` or `/usr/bin/iw` path with literal arguments, a 500 ms deadline, no shell and no PATH lookup. Missing, failing, timed-out, disconnected or ambiguous `iw` output leaves the kernel metrics in place. Only signal, transmit bitrate and frequency are retained; no SSID, station address or raw `iw` output is printed or stored. Nothing runs in the background and no history is written by this command.

## Explicit history storage

```text
barometer history [--data-dir DIR] record AT TARGET METHOD VALUE...
barometer history [--data-dir DIR] query FROM UNTIL
barometer history [--data-dir DIR] roll NOW
```

History is stored only by this explicit command, in the selected data
folder: `--data-dir DIR`, or by default `$XDG_DATA_HOME/barometer`, or
`~/.local/share/barometer`. `record` appends one sample (probe latency
in microseconds or `lost`, or Wi-Fi signal and quality) to its UTC
hour partition and creates the folder private (0700) when missing.
`query` prints raw rows for short ranges and one-minute or one-hour
summaries for wider ranges. `roll` compacts raw hours older than
24 hours to minute summaries, hours older than seven days to hour
summaries, and expires hour summaries older than 90 days. Times are
unix seconds. Invalid arguments exit 2 before any filesystem access;
an unavailable or corrupt history exits 4. See the
[history format](history-format.md) for the file layout and recovery
rules.

## Configuration

```text
barometer config [--config PATH]
barometer --config PATH
```

This prints the effective configuration and runs nothing else. With
`--config PATH` it reads exactly that selected file, read-only, and a
missing or unreadable selection exits 4 with no fallback. Without it,
it reads `$XDG_CONFIG_HOME/barometer/config`, or
`~/.config/barometer/config` when `XDG_CONFIG_HOME` is unset or
relative, and built-in defaults apply when that file is absent. A
present file that does not parse exits 2 with the physical line number;
unknown keys are reported, never ignored. When the `router` setting is
omitted, the router comes from the default route in the read-only
kernel route table; `router=none` disables it. See the
[configuration guide](CONFIG.md) for every setting and its default.

## Dashboard

`barometer dashboard [--config PATH] [--data-dir DIR] [--ephemeral]` starts an explicit foreground IPv4 loopback listener that reads only stored measurements. It does not start probes or an agent. See the [dashboard API and local build guide](DASHBOARD-MODEL.md).
