# Background agent

`barometer agent` measures the configured destinations on a schedule
and appends each round to history.

```text
barometer agent [--config PATH] [--data-dir DIR] [--once] [--rounds N] [--wifi-fixture FILE]
```

## Rounds

Each round probes the router and every configured internet host with
ICMP when the kernel allows it, and with a TCP handshake to the same
address otherwise. Internet hosts use their configured port for the
fallback. The router uses `router_tcp_port`, which defaults to 80.
Each configured DNS name is looked up through the system resolver, and
Wi-Fi signal and link quality are read from the local wireless
interface, or from `wifi_interface` when set.

When `router` is omitted, the agent reads the default gateway from the
read-only kernel route table, the same way `barometer config` does.
`router=none` disables the router. Only configured destinations are
contacted.

The probes and the Wi-Fi read of a round run side by side. Rounds start
on a steady cadence counted from the first round, one `interval_seconds`
apart. A round that overruns its slot is followed immediately by the
next one.

All rows of a round share one timestamp and are written in one atomic
partition replacement, so a crash leaves either the whole round or none
of it. A half-written trailing line left by an earlier crash is dropped
before the next append.

## Output

The agent writes one short line per stored round to standard output,
plus one line per problem such as a lost probe. Under systemd these
lines go to the user journal.

```text
barometer agent: round 4: stored 4 samples
barometer agent: round 5: router tcp lost
```

`--once` runs a single round, prints one line per result, stores the
round and exits. `--rounds N` stops after N rounds.

```text
router tcp 0.077 ms
127.0.0.1_443 tcp 0.076 ms
localhost dns 10.271 ms
laboradio0 wifi signal_dbm=-62 quality_pct=54
barometer agent: round 1: stored 4 samples
```

SIGTERM and Ctrl+C stop the agent after the current round has been
written. The agent then prints a stopping line and exits 0.

## Files

The config file is chosen as for `barometer config`. History goes to
`--data-dir` when given, otherwise to the data base (`$XDG_DATA_HOME`,
or `~/.local/share`) joined with the configured `data_folder`.

`--wifi-fixture FILE` reads `/proc/net/wireless`-shaped text from FILE
instead of the live system. Tests use it so they never read host Wi-Fi.

Invalid arguments or config exit 2. An unreadable config, data folder
or history exits 4.
