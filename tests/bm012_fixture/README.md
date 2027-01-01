# Synthetic reporter and hub fixtures

Run from the repository root:

    PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests/bm012_fixture -v

The existing Linux verification script runs the same suite. The fixture uses
Python's standard HTTP, SQLite and test libraries. It needs no separate package
or service. It binds only numeric IPv4 loopback to a kernel-selected ephemeral
port and closes the listener after the test. Test tokens are generated in memory
for each fixture; SQLite files contain only synthetic samples in a temporary
test directory.

A report identifies a synthetic machine and a bounded, contiguous batch of
sample sequences, monotonic fixture ticks and integer RTT values. The hub
rejects frames with an invalid shape, wrong token, sequence gap or conflicting
replay. An identical replay returns the same acknowledgement without recording
the sample twice. Reporters only remove precisely acknowledged rows from their
local SQLite outboxes. A refused connection or invalid acknowledgement leaves
rows pending and spaces retries with capped backoff. The tests reopen the
outbox after an outage or an intentionally discarded acknowledgement.

This is test infrastructure, not a supported wire protocol or production
feature. Hub state and backoff are in memory. The fixture does not configure or
start Barometer, send traffic to other hosts, collect measurements, implement
LAN reporting, or add a machine view to the native dashboard.

## Synthetic machine comparison preview

From the repository root, run the opt-in preview and open the local address it prints:

    PYTHONDONTWRITEBYTECODE=1 python3 tests/bm012_fixture/preview_dashboard.py

It renders two stored fixture histories, Ghost and Battlestation. These are
labels for generated data, not machines being contacted. Both timelines use
one UTC reference window and one latency scale. Gaps are unobserved, and an
unaligned series retains its numeric readings without inventing UTC times.
**Offline** means no fixture hub receipt in the last 90 seconds; it does
not mean a network measurement failed. The offset label compares the
fixture's recorded host wall clock with its explicit reference anchor. It
does not use host clock time to decide whether a report is recent.

Snapshots are read-only and bounded. The preview neither starts Barometer
nor changes its deployed CLI, dashboard or host access. Ctrl-C closes the
preview. It needs no installed packages, network service or real data.

The existing verification command drives the actual served page in an
already installed Chrome or Chromium. CI requires the browser checks to
run successfully; a local run without a working browser or Node reports
that the browser checks were unavailable. To run only the browser checks
and optionally capture local desktop and mobile screenshots:

    PYTHONDONTWRITEBYTECODE=1 python3 tests/bm012_fixture/dashboard_fixture_browser.py --require-browser --screenshots /tmp/bm012-shots
