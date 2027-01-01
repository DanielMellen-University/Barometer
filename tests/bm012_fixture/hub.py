"""Synthetic hub state and test-only authentication; no production service."""

from hmac import compare_digest
import re
from secrets import token_urlsafe

from contract import InvalidReport, machine_id


MAX_MACHINES = 8


def fixture_token():
    return "fixture-" + token_urlsafe(24)


def _looks_like_fixture_token(token):
    return isinstance(token, str) and bool(re.fullmatch(r"fixture-[a-zA-Z0-9_-]{32}", token))


class AuthRejected(ValueError):
    """A synthetic reporter did not present its own fixture token."""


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

    def authenticate(self, machine, token):
        if not _looks_like_fixture_token(token):
            raise AuthRejected("synthetic authorization rejected")
        expected = self._tokens.get(machine, self._unknown_machine_token)
        if not compare_digest(expected, token) or machine not in self._tokens:
            raise AuthRejected("synthetic authorization rejected")
