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

        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.token = fixture_token()
        self.beta_token = fixture_token()
        self.state = HubState({"sample-a": self.token, "sample-b": self.beta_token})
        self.hub = LoopbackHub(self.state)
        self.addCleanup(self.hub.close)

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

    def test_actual_unavailable_hub_preserves_durable_history_until_recovery(self):
        from outbox import Outbox
        from reporter import Outcome

        path = self.root / "a.sqlite"
        with Outbox(path, "sample-a") as outbox:
            samples = (outbox.record(1, 22), outbox.record(2, 0))
            reporter = self.reporter(outbox)
            self.assertEqual(reporter.attempt(0), Outcome.RETRY)
            self.assertEqual(reporter.attempt(99), Outcome.WAIT)
            self.assertEqual(reporter.attempt(100), Outcome.RETRY)
            self.assertEqual(reporter.attempt(299), Outcome.WAIT)
            self.assertEqual(outbox.snapshot(), samples)
        self.assertEqual(self.state.snapshot("sample-a"), ())
        self.hub.start()
        with Outbox(path, "sample-a") as recovered:
            self.assertEqual(recovered.snapshot(), samples)
            self.assertEqual(self.reporter(recovered).attempt(300), Outcome.SENT)
            self.assertEqual(recovered.snapshot(), ())
        self.assertEqual(self.state.snapshot("sample-a"), samples)

    def test_lost_ack_replay_after_reopen_does_not_duplicate_hub_history(self):
        from outbox import Outbox
        from reporter import LoopbackTransport, Outcome

        self.hub.start()
        path = self.root / "a.sqlite"
        with Outbox(path, "sample-a") as outbox:
            samples = (outbox.record(2, 51), outbox.record(4, 31))
            transport = LoopbackTransport(self.hub.port, self.token)
            # The hub commits the HTTP request, but the fixture discards its acknowledgment.
            transport.deliver(outbox.next_report())
            self.assertEqual(outbox.snapshot(), samples)
        with Outbox(path, "sample-a") as recovered:
            self.assertEqual(self.reporter(recovered).attempt(0), Outcome.SENT)
            self.assertEqual(recovered.snapshot(), ())
        self.assertEqual(self.state.snapshot("sample-a"), samples)

    def test_two_reporters_cannot_cross_authenticate_or_mix_sequences(self):
        from outbox import Outbox
        from reporter import Outcome

        self.hub.start()
        with Outbox(self.root / "a.sqlite", "sample-a") as alpha:
            with Outbox(self.root / "b.sqlite", "sample-b") as beta:
                a = alpha.record(0, 228)
                b = beta.record(0, 11)
                wrong = self.reporter(beta, self.token)
                self.assertEqual(wrong.attempt(0), Outcome.RETRY)
                self.assertEqual(beta.snapshot(), (b,))
                self.assertEqual(self.state.snapshot("sample-b"), ())
                self.assertEqual(self.reporter(alpha).attempt(0), Outcome.SENT)
                self.assertEqual(self.reporter(beta, self.beta_token).attempt(0), Outcome.SENT)
        self.assertEqual(self.state.snapshot("sample-a"), (a,))
        self.assertEqual(self.state.snapshot("sample-b"), (b,))
        self.assertEqual((a.seq, b.seq), (1, 1))

    def test_malformed_ack_over_http_never_discards_durable_rows(self):
        from unittest.mock import patch
        from contract import MAX_ACK_BODY
        from outbox import Outbox
        from reporter import Outcome

        self.hub.start()
        with Outbox(self.root / "a.sqlite", "sample-a") as outbox:
            sample = outbox.record(16, 3)
            reporter = self.reporter(outbox)
            for attempt, invalid_ack in (
                (0, b'{"v":1,"machine":"sample-b","through":1}'),
                (100, b"x" * (MAX_ACK_BODY + 1)),
            ):
                with patch("http_fixture.encode_ack", return_value=invalid_ack):
                    self.assertEqual(reporter.attempt(attempt), Outcome.RETRY)
                self.assertEqual(outbox.snapshot(), (sample,))
                self.assertEqual(self.state.snapshot("sample-a"), (sample,))
            self.assertEqual(reporter.attempt(299), Outcome.WAIT)
            self.assertEqual(reporter.attempt(300), Outcome.SENT)
            self.assertEqual(outbox.snapshot(), ())
            self.assertEqual(self.state.snapshot("sample-a"), (sample,))

    def test_recover_and_drain_multiple_wire_batches_without_duplicate_rows(self):
        from contract import MAX_BATCH
        from outbox import Outbox
        from reporter import Outcome

        with Outbox(self.root / "a.sqlite", "sample-a") as outbox:
            samples = tuple(outbox.record(i, 25) for i in range(MAX_BATCH + 2))
            reporter = self.reporter(outbox)
            self.assertEqual(reporter.attempt(0), Outcome.RETRY)
            self.hub.start()
            self.assertEqual(reporter.attempt(99), Outcome.WAIT)
            self.assertEqual(self.state.snapshot("sample-a"), ())
            self.assertEqual(reporter.attempt(100), Outcome.SENT)
            self.assertEqual(self.state.snapshot("sample-a"), samples[:MAX_BATCH])
            self.assertEqual(outbox.snapshot(), samples[MAX_BATCH:])
            self.assertEqual(reporter.attempt(100), Outcome.SENT)
            self.assertEqual(self.state.snapshot("sample-a"), samples)
            self.assertEqual(outbox.snapshot(), ())

    def test_short_ack_frame_with_valid_json_does_not_delete_durable_rows(self):
        from unittest.mock import patch
        from http_fixture import _Handler
        from outbox import Outbox
        from reporter import Outcome

        reply = _Handler._reply

        def truncated_ack(handler, status, body=b""):
            if status != 200:
                return reply(handler, status, body)
            handler.send_response(status)
            handler.send_header("Content-Type", "application/json")
            handler.send_header("Content-Length", str(len(body) + 1))
            handler.send_header("Connection", "close")
            handler.end_headers()
            # The HTTP connection closes without the byte promised by its header.
            handler.wfile.write(body)

        self.hub.start()
        with Outbox(self.root / "a.sqlite", "sample-a") as outbox:
            sample = outbox.record(1, 8)
            reporter = self.reporter(outbox)
            with patch.object(_Handler, "_reply", truncated_ack):
                self.assertEqual(reporter.attempt(0), Outcome.RETRY)
            self.assertEqual(outbox.snapshot(), (sample,))
            self.assertEqual(self.state.snapshot("sample-a"), (sample,))
            self.assertEqual(reporter.attempt(100), Outcome.SENT)
            self.assertEqual(outbox.snapshot(), ())
            self.assertEqual(self.state.snapshot("sample-a"), (sample,))

    def test_noncanonical_ack_headers_cannot_confirm_a_report(self):
        from unittest.mock import patch
        from http_fixture import _Handler
        from outbox import Outbox
        from reporter import Outcome

        def malformed_reply(framing):
            def reply(handler, status, body):
                handler.send_response(status)
                handler.send_header("Content-Type", "application/json")
                handler.send_header("Connection", "close")
                if framing != "missing":
                    length = str(len(body))
                    if framing == "padded":
                        length = "0" + length
                    handler.send_header("Content-Length", length)
                    if framing == "duplicate":
                        handler.send_header("Content-Length", length)
                    if framing == "transfer":
                        handler.send_header("Transfer-Encoding", "chunked")
                handler.end_headers()
                handler.wfile.write(body)
            return reply

        self.hub.start()
        with Outbox(self.root / "a.sqlite", "sample-a") as outbox:
            sample = outbox.record(1, 21)
            reporter = self.reporter(outbox)
            for time_ms, framing in ((0, "missing"), (100, "padded"), (300, "duplicate"), (700, "transfer")):
                with self.subTest(framing=framing):
                    with patch.object(_Handler, "_reply", malformed_reply(framing)):
                        self.assertEqual(reporter.attempt(time_ms), Outcome.RETRY)
                    self.assertEqual(outbox.snapshot(), (sample,))
                    self.assertEqual(self.state.snapshot("sample-a"), (sample,))
            self.assertEqual(reporter.attempt(1500), Outcome.SENT)
            self.assertEqual(outbox.snapshot(), ())
            self.assertEqual(self.state.snapshot("sample-a"), (sample,))
