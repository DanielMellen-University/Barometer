import unittest

from contract import InvalidReport, Sample, machine_id


class SyntheticContractTest(unittest.TestCase):
    def test_names_stay_in_a_small_synthetic_namespace(self):
        for value in ("sample-a", "sample-machine-2", "sample-" + "z" * 23):
            with self.subTest(value=value):
                self.assertEqual(machine_id(value), value)
        for value in (
            "Ghost", "sample-", "sample--a", "sample-a-", "../sample-a",
            "sample-A", "sample-a\n", "sample-a.b", "sample-" + "z" * 24, None,
        ):
            with self.subTest(value=value), self.assertRaises(InvalidReport):
                machine_id(value)

    def test_sample_requires_bounded_integer_values(self):
        self.assertEqual(Sample(1, 0, 0).rtt_us, 0)
        self.assertEqual(Sample(2**31 - 1, 2**31 - 1, 15_000_000).seq, 2**31 - 1)
        for args in (
            (True, 0, 1), (0, 0, 1), (2**31, 0, 1), (1, -1, 1),
            (1, 2**31, 1), (1, 0, -1), (1, 0, 15_000_001), (1, 0, 1.0),
        ):
            with self.subTest(args=args), self.assertRaises(InvalidReport):
                Sample(*args)


class SyntheticReportTest(unittest.TestCase):
    def test_batches_are_bounded_and_ordered(self):
        from contract import MAX_BATCH, Report

        samples = tuple(Sample(i, i, i) for i in range(1, MAX_BATCH + 1))
        self.assertEqual(Report("sample-a", samples).through, MAX_BATCH)
        for batch in (
            (), list(samples), samples + (Sample(MAX_BATCH + 1, 40, 1),),
            (samples[0], samples[2]), (samples[1], samples[1]),
            (Sample(10, 4, 0), Sample(11, 3, 0)), (None,),
        ):
            with self.subTest(batch=batch), self.assertRaises(InvalidReport):
                Report("sample-a", batch)
