"""Synthetic reporter transport and delivery control; no runtime client."""

from enum import Enum
from http.client import HTTPConnection, HTTPException
import re

from contract import (
    LOOPBACK_HOST,
    MAX_ACK_BODY,
    REPORT_PATH,
    InvalidReport,
    bounded_int,
    decode_ack,
    encode_report,
)
from hub import is_fixture_token


class DeliveryRejected(RuntimeError):
    """The hub did not return a valid fixture acknowledgment."""


class LoopbackTransport:
    def __init__(self, port, token):
        self.port = bounded_int(port, 1, 65535, "ephemeral loopback port")
        if not is_fixture_token(token):
            raise InvalidReport("invalid synthetic reporter token")
        self._token = token

    def deliver(self, report):
        conn = HTTPConnection(LOOPBACK_HOST, self.port, timeout=0.5)
        try:
            conn.request(
                "POST",
                REPORT_PATH,
                encode_report(report),
                {"Content-Type": "application/json", "Authorization": "Bearer " + self._token},
            )
            resp = conn.getresponse()
            if resp.status != 200 or resp.headers.get_all("Content-Type") != ["application/json"]:
                raise DeliveryRejected("synthetic hub did not acknowledge")
            lengths = resp.headers.get_all("Content-Length") or []
            if (
                resp.headers.get_all("Transfer-Encoding") or len(lengths) != 1
                or not re.fullmatch(r"[1-9][0-9]{0,2}", lengths[0])
                or int(lengths[0]) > MAX_ACK_BODY
            ):
                raise DeliveryRejected("synthetic acknowledgment framing is invalid")
            length = int(lengths[0])
            raw = resp.read(length)
            if len(raw) != length:
                raise DeliveryRejected("synthetic acknowledgment body is incomplete")
            try:
                return decode_ack(raw, report)
            except InvalidReport as exc:
                raise DeliveryRejected("synthetic hub returned an invalid acknowledgment") from exc
        except (OSError, HTTPException) as exc:
            raise DeliveryRejected("synthetic hub was unavailable") from exc
        finally:
            conn.close()


class Backoff:
    """Deterministic retry spacing driven by test-supplied monotonic milliseconds."""

    BASE_MS = 100
    CAP_MS = 1600

    def __init__(self):
        self._due = 0
        self._delay = self.BASE_MS
        self._seen = 0

    def ready(self, now_ms):
        bounded_int(now_ms, self._seen, 2**53 - 1, "monotonic retry clock")
        self._seen = now_ms
        return now_ms >= self._due

    def failed(self, now_ms):
        self._due = now_ms + self._delay
        self._delay = min(self._delay * 2, self.CAP_MS)

    def succeeded(self):
        self._due = 0
        self._delay = self.BASE_MS


class Outcome(Enum):
    IDLE = "idle"
    WAIT = "wait"
    RETRY = "retry"
    SENT = "sent"


class Reporter:
    def __init__(self, outbox, transport):
        self._outbox = outbox
        self._transport = transport
        self._backoff = Backoff()

    def attempt(self, now_ms):
        ready = self._backoff.ready(now_ms)
        report = self._outbox.next_report()
        if report is None:
            return Outcome.IDLE
        if not ready:
            return Outcome.WAIT
        try:
            through = self._transport.deliver(report)
        except DeliveryRejected:
            self._backoff.failed(now_ms)
            return Outcome.RETRY
        self._outbox.acknowledge(report, through)
        self._backoff.succeeded()
        return Outcome.SENT
