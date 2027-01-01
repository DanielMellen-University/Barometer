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
