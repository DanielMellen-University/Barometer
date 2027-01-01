from http.client import HTTPConnection
import unittest

from contract import LOOPBACK_HOST, REPORT_PATH, Report, Sample, decode_ack, encode_report
from http_fixture import LoopbackHub
from hub import HubState, fixture_token


class HTTPFixtureTest(unittest.TestCase):
    def setUp(self):
        self.token = fixture_token()
        self.state = HubState({"sample-a": self.token})
        self.hub = LoopbackHub(self.state)
        self.addCleanup(self.hub.close)
        self.hub.start()
        self.report = Report("sample-a", (Sample(1, 7, 5),))

    def call(self, method="POST", path=REPORT_PATH, body=None, headers=None):
        if body is None:
            body = encode_report(self.report)
        if headers is None:
            headers = {"Content-Type": "application/json", "Authorization": f"Bearer {self.token}"}
        conn = HTTPConnection(LOOPBACK_HOST, self.hub.port, timeout=2)
        try:
            conn.request(method, path, body, headers)
            resp = conn.getresponse()
            return resp.status, resp.read()
        finally:
            conn.close()

    def test_loopback_http_writes_one_synthetic_report(self):
        self.assertGreater(self.hub.port, 0)
        status, body = self.call()
        self.assertEqual(status, 200)
        self.assertEqual(decode_ack(body, self.report), 1)
        self.assertEqual(self.state.snapshot("sample-a"), self.report.samples)
        self.assertEqual(self.call("GET"), (405, b""))
        self.assertEqual(self.call(path="/"), (404, b""))

    def test_rejected_http_requests_neither_record_rows_nor_reflect_inputs(self):
        from contract import MAX_BODY

        auth = f"Bearer {self.token}"
        good = {"Content-Type": "application/json", "Authorization": auth}
        for status, body, headers in (
            (415, b"{}", {"Content-Type": "text/plain", "Authorization": auth}),
            (403, encode_report(self.report), {"Content-Type": "application/json"}),
            (403, encode_report(self.report), {**good, "Authorization": f"Bearer {fixture_token()}"}),
            (400, b"{", good),
            (400, b"", good),
            (400, b"{}", {**good, "Transfer-Encoding": "chunked"}),
            (413, b"x" * (MAX_BODY + 1), good),
        ):
            with self.subTest(status=status):
                self.assertEqual(self.call(body=body, headers=headers), (status, b""))
                self.assertEqual(self.state.snapshot("sample-a"), ())
        self.assertEqual(self.call()[0], 200)

    def test_duplicate_framing_and_authorization_fail_before_ingest(self):
        body = encode_report(self.report)
        for duplicate, status in (
            ("Content-Length", 400), ("Content-Type", 415), ("Authorization", 403)
        ):
            with self.subTest(duplicate=duplicate):
                conn = HTTPConnection(LOOPBACK_HOST, self.hub.port, timeout=2)
                try:
                    conn.putrequest("POST", REPORT_PATH)
                    for name, value in (
                        ("Content-Length", str(len(body))),
                        ("Content-Type", "application/json"),
                        ("Authorization", f"Bearer {self.token}"),
                    ):
                        conn.putheader(name, value)
                        if name == duplicate:
                            conn.putheader(name, value)
                    conn.endheaders(body)
                    response = conn.getresponse()
                    self.assertEqual((response.status, response.read()), (status, b""))
                finally:
                    conn.close()
                self.assertEqual(self.state.snapshot("sample-a"), ())

    def test_listener_construction_does_not_resolve_names(self):
        from unittest.mock import patch

        with patch("socket.getfqdn", side_effect=AssertionError("unexpected name lookup")):
            with LoopbackHub(self.state) as reserved:
                self.assertGreater(reserved.port, 0)

    def test_client_transport_validates_and_sends_a_real_http_report(self):
        from contract import InvalidReport
        from reporter import DeliveryRejected, LoopbackTransport

        for port in (0, True, "127.0.0.1", 65536):
            with self.subTest(port=port), self.assertRaises(InvalidReport):
                LoopbackTransport(port, self.token)
        with self.assertRaises(InvalidReport):
            LoopbackTransport(self.hub.port, "test token is not in fixture namespace")
        wrong = LoopbackTransport(self.hub.port, fixture_token())
        with self.assertRaises(DeliveryRejected):
            wrong.deliver(self.report)
        self.assertEqual(self.state.snapshot("sample-a"), ())
        client = LoopbackTransport(self.hub.port, self.token)
        self.assertEqual(client.deliver(self.report), 1)
        self.assertEqual(self.state.snapshot("sample-a"), self.report.samples)
