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
