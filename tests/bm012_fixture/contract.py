"""Wire types for an isolated synthetic reporter and hub; not runtime inputs."""

from __future__ import annotations

from dataclasses import dataclass
import json
import re


class InvalidReport(ValueError):
    """A wire value is not admitted by the fixture contract."""


def machine_id(value):
    """Permit only short, canonical names in the synthetic namespace."""
    if not isinstance(value, str) or not re.fullmatch(
        r"sample-[a-z0-9](?:[a-z0-9-]{0,21}[a-z0-9])?", value
    ):
        raise InvalidReport("invalid synthetic machine ID")
    return value


def bounded_int(value, minimum, maximum, name):
    # bool is a subclass of int but is not an on-wire measurement.
    if type(value) is not int or not minimum <= value <= maximum:
        raise InvalidReport(f"invalid {name}")
    return value


@dataclass(frozen=True)
class Sample:
    seq: int
    tick_ms: int
    rtt_us: int

    def __post_init__(self):
        bounded_int(self.seq, 1, 2**31 - 1, "sample sequence")
        bounded_int(self.tick_ms, 0, 2**31 - 1, "synthetic tick")
        bounded_int(self.rtt_us, 0, 15_000_000, "latency")


MAX_BATCH = 32


@dataclass(frozen=True)
class Report:
    machine: str
    samples: tuple[Sample, ...]

    def __post_init__(self):
        machine_id(self.machine)
        if (
            type(self.samples) is not tuple
            or not 1 <= len(self.samples) <= MAX_BATCH
            or any(type(sample) is not Sample for sample in self.samples)
        ):
            raise InvalidReport("invalid synthetic batch size or sample type")
        for left, right in zip(self.samples, self.samples[1:]):
            if right.seq != left.seq + 1 or right.tick_ms < left.tick_ms:
                raise InvalidReport("synthetic samples must be ordered and contiguous")

    @property
    def through(self):
        return self.samples[-1].seq


MAX_BODY = 2048
WIRE_VERSION = 1


def encode_report(report):
    payload = {
        "v": WIRE_VERSION,
        "machine": report.machine,
        "samples": [[s.seq, s.tick_ms, s.rtt_us] for s in report.samples],
    }
    return json.dumps(payload, separators=(",", ":")).encode("ascii")


def _unique_fields(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise InvalidReport("duplicate synthetic wire field")
        result[name] = value
    return result


def decode_report(body):
    if type(body) is not bytes or not 1 <= len(body) <= MAX_BODY:
        raise InvalidReport("invalid synthetic report size")
    try:
        value = json.loads(body.decode("ascii"), object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError) as exc:
        raise InvalidReport("invalid synthetic report encoding") from exc
    if (
        type(value) is not dict or set(value) != {"v", "machine", "samples"}
        or type(value["v"]) is not int or value["v"] != WIRE_VERSION
        or type(value["samples"]) is not list
        or not 1 <= len(value["samples"]) <= MAX_BATCH
    ):
        raise InvalidReport("invalid synthetic report fields")
    samples = []
    for row in value["samples"]:
        if type(row) is not list or len(row) != 3:
            raise InvalidReport("invalid synthetic sample fields")
        samples.append(Sample(*row))
    return Report(value["machine"], tuple(samples))


MAX_ACK_BODY = 96


def encode_ack(report):
    data = {"v": WIRE_VERSION, "machine": report.machine, "through": report.through}
    return json.dumps(data, separators=(",", ":")).encode("ascii")


def decode_ack(body, report):
    if type(body) is not bytes or not 1 <= len(body) <= MAX_ACK_BODY:
        raise InvalidReport("invalid synthetic acknowledgment size")
    try:
        data = json.loads(body.decode("ascii"), object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError) as exc:
        raise InvalidReport("invalid synthetic acknowledgment encoding") from exc
    if (
        type(data) is not dict or set(data) != {"v", "machine", "through"}
        or type(data["v"]) is not int or data["v"] != WIRE_VERSION
        or data["machine"] != report.machine or type(data["through"]) is not int
        or data["through"] != report.through
    ):
        raise InvalidReport("synthetic acknowledgment does not match report")
    return data["through"]


LOOPBACK_HOST = "127.0.0.1"
REPORT_PATH = "/fixture/v1/report"
