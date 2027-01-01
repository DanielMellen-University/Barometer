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
LAN reporting, or add a machine view to the dashboard.
