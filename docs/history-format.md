# History storage and text format (BM-005)

Barometer stores history only when the operator explicitly runs the
`history` command. Probes and the Wi-Fi command write nothing by
themselves. The background agent (`barometer agent`) also appends each scheduled round here, one atomic write per round.

```text
barometer history [--data-dir DIR] record AT TARGET METHOD VALUE...
barometer history [--data-dir DIR] query FROM UNTIL
barometer history [--data-dir DIR] roll NOW
```

`AT`, `FROM`, `UNTIL` and `NOW` are unix seconds. For `tcp`, `udp`,
`dns` and `icmp`, VALUE is a latency in microseconds or the word
`lost`. For `wifi`, VALUE is a signal in dBm (or `-`) and a quality
percentage (or `-`), with at least one of the two present. `TARGET` is
a short operator-chosen label (letters, digits, dots, hyphens and
underscores, at most 64 bytes); it is never used as a path, and no
SSID, address, payload or credential is stored.

## Data folder

Without `--data-dir`, the folder is `$XDG_DATA_HOME/barometer` when
`XDG_DATA_HOME` is an absolute path, otherwise
`~/.local/share/barometer`. An explicit `--data-dir` must be one
absolute, normalized path. `record` creates the folder with mode 0700
when missing. `query` and `roll` never create it; a missing folder is
an empty history. An existing folder that is a symlink, not a
directory, or group- or other-writable is refused.

The only files Barometer touches are partition leaves directly inside
that folder: `raw-H.tsv`, `minute-H.tsv` and `hour-H.tsv`, where `H`
is the UTC hour start in unix seconds, and `daily-D.tsv`, where `D`
is a UTC day start. Unrelated files are ignored and
never touched. A partition leaf that is a symlink or not a regular
file is refused.

## File format

Each partition covers one UTC hour and starts with an envelope line:

```text
barometer-history-v1<TAB>raw|minute|hour<TAB>hour_start_unix_seconds<LF>
```

Raw rows are tab-separated, one record per sample:

```text
timestamp_s  target  method  latency_us  lost  signal_dbm  quality_pct
```

Method is `tcp`, `udp`, `dns`, `icmp` or `wifi`. A dash means no
measurement; zero latency is valid and distinct from loss. A lost
probe has no latency. A Wi-Fi row holds only signal and/or quality.

Appending reads the existing page with `std.sys.Fs.read_text`,
validates it, drops only a half-written final line without LF, and
rewrites the page atomically and durably with `std.sys.write_text`.
A corrupt complete row refuses the append, as does an hour that
already has a minute or hour summary. A raw hour holds at most 4,096
records and one MiB including its envelope.

Summary rows store integer counts, sums and extrema so rolling
weights measurements rather than averaging means:

```text
bucket_s  target  method  count  lost  latency_n  latency_total_us  latency_min_us  latency_max_us  signal_n  signal_total_dbm  quality_n  quality_total_pct
```

Latency average is `latency_total_us / latency_n`, loss is
`lost / count` for probes, and signal and quality averages use their
own presence counts. Averages are derived when reporting; the stored
totals stay exact. Newly compacted radio rows append four optional
columns: `signal_min_dbm`, `signal_max_dbm`, `quality_min_pct`,
and `quality_max_pct`. Each field pair is either measured or two
dashes. Older 13-column buckets are readable and still contribute
their weighted averages, but supply no extrema. An older contributing
bucket makes the corresponding overall extrema unknown; its average
is not substituted as a minimum or maximum.

## Query and rolling

`query FROM UNTIL` reads the half-open range `[FROM, UNTIL)`, at most
90 days. Short ranges report raw rows, ranges of a day or more report
one-minute summaries when present, and ranges of a week or more
report one-hour summaries when present, falling back only to a tier
that exists. Each reported partition is preceded by one
`# tier=<tier> hour=<hour_start>` line, followed by the stored rows
that fall in the range. Only complete summary bins inside the range
are reported. A corrupt page in the selected tier fails the query
with exit 4 instead of silently falling back.

`roll NOW` compacts partitions as of the explicit time `NOW`:

- a raw hour whose whole hour is more than 24 hours old becomes
  one-minute summaries;
- a minute or raw hour whose whole hour is more than seven days old
  becomes one-hour summaries;
- redundant raw or minute sources left by an interrupted roll are
  removed once the verified summary exists;
- hour summaries more than 90 days old expire and are removed;
- each finalized source hour contributes once to its UTC daily file
  before detail is pruned; entire daily files expire after 30 days
  independently of the raw and hourly tiers.

Daily files keep exact per-minute weighted measures for fractional
local-time offsets and elapsed-hour boundaries. Older hour-only
buckets contribute to daily metrics only when wholly inside a local date,
and to local-hour findings only when wholly inside a local reporting hour.
When intact raw coverage is available, daily files also keep compact
per-round normal, slow and loss predicates for counting measured lag
starts, not raw durations or inferred causes. A gap, ambiguous history,
or an older archive without those predicates cannot establish zero lag.
The dashboard only reads these files. Use one writer per data folder
when running explicit history compaction.

A summary is written and read back for verification before any source
file is removed. Rolling prints one `rolled`, `removed` or `expired`
line per file, or `nothing to roll`. Invalid arguments exit 2 before
any filesystem access; an unavailable or corrupt history exits 4.

Tests use synthetic records and disposable temporary folders only. No
test reads or writes a real user history folder.
