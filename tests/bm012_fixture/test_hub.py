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
