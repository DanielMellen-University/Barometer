"""Synthetic hub state and test-only authentication; no production service."""

from hmac import compare_digest
import re
from secrets import token_urlsafe

from contract import InvalidReport, Report, machine_id


MAX_MACHINES = 8
MAX_HUB_SAMPLES = 256


def fixture_token():
    return "fixture-" + token_urlsafe(24)


def _looks_like_fixture_token(token):
    return isinstance(token, str) and bool(re.fullmatch(r"fixture-[a-zA-Z0-9_-]{32}", token))


class AuthRejected(ValueError):
    """A synthetic reporter did not present its own fixture token."""


class HubFull(RuntimeError):
    """The hub fixture is full; do not evict or partly accept a batch."""


class HubState:
    def __init__(self, tokens):
        if not 1 <= len(tokens) <= MAX_MACHINES:
            raise InvalidReport("invalid synthetic hub machine count")
        self._tokens = {machine_id(machine): token for machine, token in tokens.items()}
        if not all(_looks_like_fixture_token(token) for token in self._tokens.values()):
            raise InvalidReport("invalid synthetic hub token format")
        if len(set(self._tokens.values())) != len(self._tokens):
            raise InvalidReport("synthetic hub tokens must be distinct")
        self._unknown_machine_token = fixture_token()
        self._samples = {machine: [] for machine in self._tokens}

    def authenticate(self, machine, token):
        if not _looks_like_fixture_token(token):
            raise AuthRejected("synthetic authorization rejected")
        expected = self._tokens.get(machine, self._unknown_machine_token)
        if not compare_digest(expected, token) or machine not in self._tokens:
            raise AuthRejected("synthetic authorization rejected")

    def ingest(self, report, token):
        if type(report) is not Report:
            raise InvalidReport("expected a synthetic report")
        self.authenticate(report.machine, token)
        local = self._samples[report.machine]
        first_seq = report.samples[0].seq
        if first_seq > len(local) + 1:
            raise InvalidReport("synthetic reports must advance without gaps")
        overlap = min(len(report.samples), len(local) + 1 - first_seq)
        if report.samples[:overlap] != tuple(local[first_seq - 1 : first_seq - 1 + overlap]):
            raise InvalidReport("synthetic replay conflicts with stored samples")
        new = report.samples[overlap:]
        if local and new and new[0].tick_ms < local[-1].tick_ms:
            raise InvalidReport("synthetic report crossed a decreasing tick boundary")
        if len(local) + len(new) > MAX_HUB_SAMPLES:
            raise HubFull("synthetic hub machine history is full")
        local.extend(new)
        return report.through

    def snapshot(self, machine):
        return tuple(self._samples[machine])
