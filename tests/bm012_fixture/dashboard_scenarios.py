"""Deterministic synthetic/recorded stand-ins; never reads a system clock or host."""

from contract import Report, Sample
from dashboard_snapshot import HOSTS, SampleAnchor, snapshot
from hub import HubState, fixture_token


FIXTURE_NOW = 1_799_967_600_000  # 2027-01-14 03:00:00 UTC
CADENCE_MS = 15_000
SCENARIOS = ("comparison", "healthy", "unaligned", "empty")


def dashboard_scenario(name):
    if name not in SCENARIOS:
        raise ValueError("unknown dashboard fixture")
    tokens = {host: fixture_token() for host in HOSTS}
    hub = HubState(tokens)
    receipts = dict.fromkeys(HOSTS)
    anchors = dict.fromkeys(HOSTS)
    if name == "empty":
        return snapshot(hub, FIXTURE_NOW, receipts, anchors)
    for index, host in enumerate(HOSTS):
        stale = name == "comparison" and index == 1
        ticks = (940_000, 25_000)[index]
        latency = (
            (12_000, 17_000, 14_000, 67_000, 20_000, 11_000, 18_000, 23_000),
            (52_000, 59_000, 41_000, 97_000, 110_000, 82_000, 58_000, 49_000),
        )[index]
        rows = tuple(
            Sample(seq, ticks + offset * CADENCE_MS, rtt)
            for seq, (offset, rtt) in enumerate(zip((0, 1, 2, 3, 6, 7, 8, 9), latency), 1)
        )
        hub.ingest(Report(host, rows), tokens[host])
        last_seen = FIXTURE_NOW - (225_000 if stale else (7_000, 13_000)[index])
        receipts[host] = last_seen
        observed = last_seen - 2_000
        if name != "unaligned" or index == 0:
            offset = 123_000 if name == "comparison" and index == 0 else 0
            anchors[host] = SampleAnchor(rows[-1].tick_ms, observed, observed + offset)
    return snapshot(hub, FIXTURE_NOW, receipts, anchors)
