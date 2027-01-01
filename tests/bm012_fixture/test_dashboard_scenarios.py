import unittest

from dashboard_scenarios import FIXTURE_NOW, dashboard_scenario


class DashboardScenarioTest(unittest.TestCase):
    def test_comparison_has_independent_receipts_clock_offsets_and_sequences(self):
        result = dashboard_scenario("comparison")
        ghost, battle = result["hosts"]
        self.assertEqual(result["fixture_now_ms"], FIXTURE_NOW)
        self.assertEqual(ghost["clock_offset_ms"], 123_000)
        self.assertEqual(FIXTURE_NOW - ghost["last_received_ms"], 7000)
        self.assertEqual(battle["clock_offset_ms"], 0)
        self.assertEqual(FIXTURE_NOW - battle["last_received_ms"], 225000)
        self.assertEqual(ghost["readings"][-1], [8, FIXTURE_NOW - 9000, 23000])
        self.assertEqual(battle["readings"][-1], [8, FIXTURE_NOW - 227000, 49000])
        self.assertEqual(ghost["readings"][4][1] - ghost["readings"][3][1], 45000)
        self.assertEqual(result, dashboard_scenario("comparison"))

    def test_healthy_unaligned_and_empty_scenarios_are_distinct(self):
        online = dashboard_scenario("healthy")["hosts"]
        self.assertTrue(all(item["last_received_ms"] is not None for item in online))
        unknown = dashboard_scenario("unaligned")["hosts"][1]
        self.assertIsNone(unknown["clock_offset_ms"])
        self.assertTrue(all(at is None for _, at, _ in unknown["readings"]))
        empty = dashboard_scenario("empty")["hosts"]
        self.assertTrue(all(not item["readings"] and item["last_received_ms"] is None for item in empty))
        with self.assertRaises(ValueError):
            dashboard_scenario("../unknown")
