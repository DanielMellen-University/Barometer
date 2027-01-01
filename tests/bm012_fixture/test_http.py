from http.client import HTTPConnection
import unittest

from contract import LOOPBACK_HOST, REPORT_PATH, Report, Sample, decode_ack, encode_report
from http_fixture import LoopbackHub
from hub import HubState, fixture_token


class HTTPFixtureTest(unittest.TestCase):
    def setUp(self):
        self.token = fixture_token()
        self.state = HubState({"sample-a": self.token})
        self.hub = self.enterContext(LoopbackHub(self.state))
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
