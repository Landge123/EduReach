import unittest
from readiness import assess, valid_response


class TestReadiness(unittest.TestCase):
    def test_boundary_and_tail(self):
        self.assertTrue(assess([2.0]*95 + [3.0]*5, 0)["pass"])
        self.assertFalse(assess([2.0]*94 + [3.0]*6, 0)["pass"])
        self.assertFalse(assess([0.1]*100, 1)["pass"])
        self.assertFalse(assess([], 0)["pass"])

    def test_identity_and_scope(self):
        self.assertTrue(valid_response("auth/me", {"id": "a"}, "a"))
        self.assertFalse(valid_response("auth/me", {"id": "b"}, "a"))
        self.assertFalse(valid_response("contacts/", [{"full_name": "b"}], "a"))
        self.assertFalse(valid_response("contacts/", [], "a"))
        self.assertTrue(valid_response("contacts/", [{"full_name": "a"}], "a"))
        self.assertFalse(valid_response("campaigns/", [{"id":"foreign"}], "a"))
