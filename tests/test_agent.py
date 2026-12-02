import unittest
from agent.engine import changed_lines, proposals, test_plan, passed


class ReviewLogicTests(unittest.TestCase):
    def test_candidate_restricted_to_changed_lines(self):
        old = "def f(x):\n    y = x + 1\n    return y >= 50\n"
        new = old.replace(">=", ">")
        choices = proposals(new, changed_lines(old, new))
        self.assertEqual([code for code, label in choices], [old])

    def test_generated_contract_straddles_threshold(self):
        cfg = {"module":"demo/shipping.py","rules":[{"function":"price","threshold":50,"op":">=","then":0,"otherwise":5}]}
        cases = test_plan("",cfg)["cases"]
        self.assertEqual([(c["input"],c["expected"]) for c in cases], [(49,5),(50,0),(51,0)])

    def test_fail_closed(self):
        self.assertFalse(passed({"error":"timeout"}))
        self.assertFalse(passed({"checks":0,"failed":[]}))
        self.assertFalse(passed({"checks":1,"failed":["boundary"]}))
