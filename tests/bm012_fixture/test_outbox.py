from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from contract import InvalidReport
from outbox import Outbox


class OutboxTest(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(TemporaryDirectory())
        self.path = Path(root) / "synthetic.sqlite"

    def test_outbox_cannot_be_reopened_as_a_different_machine(self):
        with Outbox(self.path, "sample-a") as first:
            self.assertEqual(first.machine, "sample-a")
        with self.assertRaises(InvalidReport):
            Outbox(self.path, "sample-b")
        with Outbox(self.path, "sample-a") as reopened:
            self.assertEqual(reopened.machine, "sample-a")

    def test_committed_samples_survive_close_and_bad_input_does_not_advance(self):
        with Outbox(self.path, "sample-a") as outbox:
            first = outbox.record(10, 42)
            with self.assertRaises(InvalidReport):
                outbox.record(9, 70)
            with self.assertRaises(InvalidReport):
                outbox.record(11, -1)
        with Outbox(self.path, "sample-a") as reopened:
            self.assertEqual(reopened.snapshot(), (first,))
            second = reopened.record(11, 0)
            self.assertEqual(second.seq, 2)
            self.assertEqual(reopened.snapshot(), (first, second))

    def test_full_outbox_never_discards_unacknowledged_history(self):
        from outbox import MAX_PENDING, QueueFull

        with Outbox(self.path, "sample-b") as outbox:
            original = tuple(outbox.record(i, i) for i in range(MAX_PENDING))
            with self.assertRaises(QueueFull):
                outbox.record(MAX_PENDING, 1)
        with Outbox(self.path, "sample-b") as reopened:
            self.assertEqual(reopened.snapshot(), original)

    def test_reports_use_only_the_oldest_bounded_batch(self):
        from contract import MAX_BATCH

        with Outbox(self.path, "sample-a") as outbox:
            self.assertIsNone(outbox.next_report())
            all_samples = tuple(outbox.record(i, i) for i in range(MAX_BATCH + 2))
            report = outbox.next_report()
            self.assertEqual(report.samples, all_samples[:MAX_BATCH])
            self.assertEqual(outbox.snapshot(), all_samples)
            self.assertEqual(outbox.next_report(), report)
