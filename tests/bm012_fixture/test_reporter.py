import unittest

from contract import InvalidReport
from reporter import Backoff


class BackoffTest(unittest.TestCase):
    def test_exponential_backoff_caps_and_resets_after_success(self):
        backoff = Backoff()
        now = 0
        for delay_ms in (100, 200, 400, 800, 1600, 1600, 1600):
            self.assertTrue(backoff.ready(now))
            backoff.failed(now)
            self.assertFalse(backoff.ready(now + delay_ms - 1))
            now += delay_ms
        self.assertTrue(backoff.ready(now))
        backoff.succeeded()
        self.assertTrue(backoff.ready(now))
        backoff.failed(now)
        self.assertFalse(backoff.ready(now + 99))
        self.assertTrue(backoff.ready(now + 100))
        with self.assertRaises(InvalidReport):
            backoff.ready(now)


class ReporterTest(unittest.TestCase):
    def setUp(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from http_fixture import LoopbackHub
        from hub import HubState, fixture_token

        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.token = fixture_token()
        self.beta_token = fixture_token()
        self.state = HubState({"sample-a": self.token, "sample-b": self.beta_token})
        self.hub = self.enterContext(LoopbackHub(self.state))

    def reporter(self, outbox, token=None):
        from reporter import LoopbackTransport, Reporter

        return Reporter(outbox, LoopbackTransport(self.hub.port, token or self.token))

    def test_reporter_only_drains_after_valid_http_acknowledgment(self):
        from outbox import Outbox
        from reporter import Outcome

        self.hub.start()
        with Outbox(self.root / "a.sqlite", "sample-a") as outbox:
            reporter = self.reporter(outbox)
            self.assertEqual(reporter.attempt(0), Outcome.IDLE)
            sample = outbox.record(1, 29)
            self.assertEqual(reporter.attempt(1), Outcome.SENT)
            self.assertEqual(self.state.snapshot("sample-a"), (sample,))
            self.assertEqual(outbox.snapshot(), ())
            self.assertEqual(reporter.attempt(1), Outcome.IDLE)
