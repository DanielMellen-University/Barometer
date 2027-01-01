"""Synthetic reporter transport and delivery control; no runtime client."""

from http.client import HTTPConnection, HTTPException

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
            try:
                return decode_ack(resp.read(MAX_ACK_BODY + 1), report)
            except InvalidReport as exc:
                raise DeliveryRejected("synthetic hub returned an invalid acknowledgment") from exc
        except (OSError, HTTPException) as exc:
            raise DeliveryRejected("synthetic hub was unavailable") from exc
        finally:
            conn.close()
