"""Wire types for an isolated synthetic reporter and hub; not runtime inputs."""

from dataclasses import dataclass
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


@dataclass(frozen=True, slots=True)
class Sample:
    seq: int
    tick_ms: int
    rtt_us: int

    def __post_init__(self):
        bounded_int(self.seq, 1, 2**31 - 1, "sample sequence")
        bounded_int(self.tick_ms, 0, 2**31 - 1, "synthetic tick")
        bounded_int(self.rtt_us, 0, 15_000_000, "latency")


MAX_BATCH = 32


@dataclass(frozen=True, slots=True)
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
