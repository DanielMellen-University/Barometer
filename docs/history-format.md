# History text format (BM-005 draft)

The history model and tests currently work on in-memory fixtures. Barometer
does not yet append, read or roll history on disk. There is no new command,
automatic history collection or migration in this draft.

## Data and framing

A partition covers one UTC hour. Its envelope is
`barometer-history-v1<TAB>raw|minute|hour<TAB>hour_start_unix_seconds<LF>`,
followed by tab-separated rows. The planned leaf names are
`raw-H.tsv`, `minute-H.tsv` and `hour-H.tsv`, with that same canonical,
hour-aligned value for `H`. An input must have the expected tier and hour.
The writer never uses sample labels to build paths.

Raw rows have seven fields:

```text
timestamp_s  label  method  latency_us  lost  signal_dbm  quality_pct
```

The columns above are separated by tabs on disk. Method is one of
`tcp`, `udp`, `dns`, `icmp` or `wifi`. A dash means no measurement;
zero latency is valid and distinct from loss. A lost probe has no latency.
A Wi-Fi row holds only signal and/or quality. Labels are nonsecret,
operator-chosen ASCII identifiers: letters, digits, dots, hyphens and
underscores, at most 64 bytes. No packet, URL, payload, credentials or
SSID is collected. A complete invalid row rejects the page. A final raw
fragment without LF is ignored; the decoder records the last valid byte
boundary. Summaries must be fully terminated and valid.

Summary rows store integer counts, sums and extrema so the next roll
weights the measurements rather than averaging means:

```text
bucket_s  label  method  count  lost  latency_n  latency_total_us  latency_min_us  latency_max_us  signal_n  signal_total_dbm  quality_n  quality_total_pct
```

Latency mean is `latency_total_us / latency_n` when the count is nonzero;
loss is `lost / count` for probes. Signal and quality have their own
presence counts. Zero measurement counts use zero totals; unavailable
means are not interpreted as observed zero. A raw hour is limited to
4,096 records and one MiB including its envelope. Duplicate or
out-of-hour summary rows are refused.

## Range and retention rules

A query covers `[from, until)`, up to 90 days. Short queries favor
available raw samples, wider queries favor minute or hourly summaries,
and a fully contained bin can be reported without inventing values for
a partial overlap. The retention planner considers one complete hour at
a time: after 24 hours it can summarize raw rows by minute, and after
seven days it can summarize them by hour. These are plans or in-memory
preview bytes, not completed disk operations.

Disk support requires a separately authorized Barometer filesystem
capability. It must use an explicitly selected, private application
directory; the usual location can be suggested from
`$XDG_DATA_HOME/barometer` or `~/.local/share/barometer`, but nothing
is opened or created implicitly. Rolling must only touch hours and
files created and verified by Barometer, refuse symlinks and unrelated
files, and preserve a valid source until replacement data is durable.
Persistence and retention tests must use disposable directories only.
