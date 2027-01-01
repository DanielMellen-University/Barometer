import unittest

from contract import Report, Sample
from dashboard_snapshot import HOSTS, SampleAnchor, snapshot
from hub import HubState, fixture_token


class DashboardSnapshotTest(unittest.TestCase):
    def setUp(self):
        self.tokens = {host: fixture_token() for host in HOSTS}
        self.hub = HubState(self.tokens)

    def test_aligns_host_local_ticks_without_exposing_token_or_merging_sequences(self):
        a, b = HOSTS
        self.hub.ingest(Report(a, (Sample(1, 400, 0), Sample(2, 600, 9000))), self.tokens[a])
        self.hub.ingest(Report(b, (Sample(1, 2000, 35000),)), self.tokens[b])
        result = snapshot(self.hub, 400000, {a: 340100, b: 340100}, {
            a: SampleAnchor(600, 340000, 395000),
            b: SampleAnchor(2000, 340000, 340000),
        })
        self.assertEqual(result, {
            "version": 1, "fixture_now_ms": 400000,
            "hosts": [
                {"id": a, "last_received_ms": 340100, "clock_offset_ms": 55000,
                 "readings": [[1, 339800, 0], [2, 340000, 9000]]},
                {"id": b, "last_received_ms": 340100, "clock_offset_ms": 0,
                 "readings": [[1, 340000, 35000]]},
            ],
        })

    def test_missing_anchor_keeps_latency_but_never_invents_aligned_time(self):
        a, b = HOSTS
        self.hub.ingest(Report(a, (Sample(1, 700, 10000),)), self.tokens[a])
        hosts = snapshot(self.hub, 1000, {a: 800, b: None}, {a: None, b: None})["hosts"]
        self.assertEqual(hosts[0]["readings"], [[1, None, 10000]])
        self.assertIsNone(hosts[0]["clock_offset_ms"])
        self.assertEqual(hosts[1]["readings"], [])

    def test_empty_host_cannot_supply_an_orphan_clock_anchor(self):
        a, b = HOSTS
        with self.assertRaisesRegex(ValueError, "invalid dashboard fixture anchor"):
            snapshot(self.hub, 1000, {a: None, b: None},
                     {a: SampleAnchor(400, 700, 710), b: None})

    def test_rejects_inconsistent_receipt_or_impossible_observation(self):
        a, b = HOSTS
        self.hub.ingest(Report(a, (Sample(1, 300, 10000),)), self.tokens[a])
        for receipt, anchor in (
            (None, None), (1001, None), (800, SampleAnchor(300, 900, 900)),
        ):
            with self.subTest(receipt=receipt, anchor=anchor), self.assertRaises(ValueError):
                snapshot(self.hub, 1000, {a: receipt, b: None}, {a: anchor, b: None})
