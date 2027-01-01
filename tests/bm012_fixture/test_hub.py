import unittest

from contract import InvalidReport
from hub import AuthRejected, HubState, fixture_token


class HubStateTest(unittest.TestCase):
    def setUp(self):
        self.alpha = fixture_token()
        self.beta = fixture_token()
        self.hub = HubState({"sample-alpha": self.alpha, "sample-beta": self.beta})

    def test_tokens_are_ephemeral_and_machine_specific(self):
        self.assertNotEqual(self.alpha, self.beta)
        self.hub.authenticate("sample-alpha", self.alpha)
        self.hub.authenticate("sample-beta", self.beta)
        for machine, token in (
            ("sample-alpha", self.beta), ("sample-alpha", fixture_token()),
            ("sample-other", self.alpha), ("sample-beta", None), ("sample-alpha", "not a token"),
        ):
            with self.subTest(machine=machine), self.assertRaisesRegex(
                AuthRejected, "^synthetic authorization rejected$"
            ):
                self.hub.authenticate(machine, token)
        for tokens in (
            {}, {"sample-alpha": self.alpha, "sample-beta": self.alpha},
            {"bad-real-name": self.alpha}, {"sample-alpha": "not a token"},
            {f"sample-{i}": fixture_token() for i in range(9)},
        ):
            with self.subTest(count=len(tokens)), self.assertRaises(InvalidReport):
                HubState(tokens)

    def test_first_sequences_are_local_to_each_machine(self):
        from contract import Report, Sample

        a1, b1 = Sample(1, 10, 121), Sample(1, 9, 71)
        a2 = Sample(2, 10, 12)
        for machine, sample, token in (
            ("sample-alpha", a1, self.alpha), ("sample-beta", b1, self.beta),
            ("sample-alpha", a2, self.alpha),
        ):
            self.assertEqual(self.hub.ingest(Report(machine, (sample,)), token), sample.seq)
        for report in (
            Report("sample-alpha", (Sample(4, 30, 6),)),
            Report("sample-alpha", (Sample(3, 8, 4),)),
        ):
            with self.subTest(report=report), self.assertRaises(InvalidReport):
                self.hub.ingest(report, self.alpha)
        self.assertEqual(self.hub.snapshot("sample-alpha"), (a1, a2))
        self.assertEqual(self.hub.snapshot("sample-beta"), (b1,))

    def test_replay_is_idempotent_but_a_conflicting_prefix_is_atomic(self):
        from contract import Report, Sample

        a, b, c, d = (Sample(i, i, i) for i in range(1, 5))
        initial = Report("sample-alpha", (a, b))
        self.assertEqual(self.hub.ingest(initial, self.alpha), 2)
        self.assertEqual(self.hub.ingest(initial, self.alpha), 2)
        overlap = Report("sample-alpha", (b, c))
        self.assertEqual(self.hub.ingest(overlap, self.alpha), 3)
        self.assertEqual(self.hub.ingest(initial, self.alpha), 2)
        with self.assertRaisesRegex(InvalidReport, "replay conflicts"):
            self.hub.ingest(Report("sample-alpha", (Sample(3, 3, 99), d)), self.alpha)
        self.assertEqual(self.hub.snapshot("sample-alpha"), (a, b, c))

    def test_capacity_refuses_whole_batch_and_keeps_replay_valid(self):
        from contract import MAX_BATCH, Report, Sample
        from hub import HubFull, MAX_HUB_SAMPLES

        samples = tuple(Sample(i, i, i) for i in range(1, MAX_HUB_SAMPLES + 1))
        for start in range(0, len(samples), MAX_BATCH):
            batch = Report("sample-alpha", samples[start : start + MAX_BATCH])
            self.hub.ingest(batch, self.alpha)
        self.assertEqual(self.hub.ingest(batch, self.alpha), MAX_HUB_SAMPLES)
        with self.assertRaises(HubFull):
            full = Report(
                "sample-alpha", (samples[-1], Sample(MAX_HUB_SAMPLES + 1, 500, 2))
            )
            self.hub.ingest(full, self.alpha)
        self.assertEqual(self.hub.snapshot("sample-alpha"), samples)
        self.assertEqual(self.hub.snapshot("sample-beta"), ())
