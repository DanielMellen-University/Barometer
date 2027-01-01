"""Redacted snapshot for the isolated multi-machine dashboard fixture."""

from dataclasses import dataclass

from contract import bounded_int
from hub import HubState

HOSTS = ("sample-ghost", "sample-battlestation")
MAX_EPOCH_MS = 4_102_444_800_000  # 2100-01-01 UTC
MAX_CLOCK_OFFSET_MS = 86_400_000


@dataclass(frozen=True)
class SampleAnchor:
    """An explicitly paired reporter monotonic tick and common fixture time."""

    tick_ms: int
    observed_ms: int
    host_wall_ms: int

    def __post_init__(self):
        bounded_int(self.tick_ms, 0, 2**31 - 1, "anchor tick")
        bounded_int(self.observed_ms, 0, MAX_EPOCH_MS, "anchor observation")
        bounded_int(self.host_wall_ms, 0, MAX_EPOCH_MS, "anchor wall time")
        bounded_int(self.offset_ms, -MAX_CLOCK_OFFSET_MS, MAX_CLOCK_OFFSET_MS, "clock offset")

    @property
    def offset_ms(self):
        return self.host_wall_ms - self.observed_ms


def snapshot(hub, now_ms, receipts, anchors):
    """Read bounded numeric fields only; do not expose reporter tokens or raw metadata."""
    bounded_int(now_ms, 0, MAX_EPOCH_MS, "fixture snapshot time")
    if type(hub) is not HubState or set(receipts) != set(HOSTS) or set(anchors) != set(HOSTS):
        raise ValueError("invalid dashboard fixture source")
    hosts = []
    for identity in HOSTS:
        receipt = receipts[identity]
        if receipt is not None:
            bounded_int(receipt, 0, now_ms, "hub receipt")
        anchor = anchors[identity]
        if anchor is not None and (type(anchor) is not SampleAnchor or receipt is None):
            raise ValueError("invalid dashboard fixture anchor")
        readings = []
        samples = hub.snapshot(identity)
        if bool(samples) != (receipt is not None):
            raise ValueError("fixture receipt does not match stored data")
        for sample in samples:
            observed = None
            if anchor is not None:
                observed = anchor.observed_ms + sample.tick_ms - anchor.tick_ms
                bounded_int(observed, 0, receipt, "aligned sample time")
            readings.append([sample.seq, observed, sample.rtt_us])
        hosts.append({
            "id": identity,
            "last_received_ms": receipt,
            "clock_offset_ms": None if anchor is None else anchor.offset_ms,
            "readings": readings,
        })
    return {"version": 1, "fixture_now_ms": now_ms, "hosts": hosts}
