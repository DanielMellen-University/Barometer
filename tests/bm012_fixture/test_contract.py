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

    def test_wire_roundtrip_and_strict_fields(self):
        from contract import MAX_BATCH, MAX_BODY, Report, decode_report, encode_report

        report = Report(
            "sample-" + "z" * 23,
            tuple(Sample(2**31 - i, 2**31 - 1, 15_000_000) for i in range(MAX_BATCH, 0, -1)),
        )
        wire = encode_report(report)
        self.assertLessEqual(len(wire), MAX_BODY)
        self.assertEqual(decode_report(wire), report)
        for invalid in (
            b"", b"x" * (MAX_BODY + 1), b"\xff", b"[]",
            b'{"v":1,"v":1,"machine":"sample-a","samples":[[1,0,1]]}',
            b'{"v":true,"machine":"sample-a","samples":[[1,0,1]]}',
            b'{"v":2,"machine":"sample-a","samples":[[1,0,1]]}',
            b'{"v":1,"machine":"sample-a","samples":[[1,0,1]],"extra":0}',
            b'{"v":1,"machine":"sample-a","samples":[[1,0]]}',
            b'{"v":1,"machine":"sample-a","samples":[{"seq":1}]}',
            b'{"v":1,"machine":"sample-a","samples":[[1,0,NaN]]}',
        ):
            with self.subTest(invalid=invalid[:100]), self.assertRaises(InvalidReport):
                decode_report(invalid)

    def test_wire_acknowledgment_is_bounded_and_bound_to_machine_and_batch(self):
        from contract import MAX_ACK_BODY, Report, decode_ack, encode_ack

        report = Report("sample-a", (Sample(1, 0, 42),))
        self.assertEqual(decode_ack(encode_ack(report), report), 1)
        for body in (
            b"x" * (MAX_ACK_BODY + 1),
            b'{"v":1,"machine":"sample-a","through":true}',
            b'{"v":1,"machine":"sample-b","through":1}',
            b'{"v":1,"machine":"sample-a","through":2}',
            b'{"v":2,"machine":"sample-a","through":1}',
            b'{"v":1,"machine":"sample-a","through":1,"through":1}',
        ):
            with self.subTest(body=body), self.assertRaises(InvalidReport):
                decode_ack(body, report)
