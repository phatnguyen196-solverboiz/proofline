import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent.engine import review


SOURCE = "def fee(total):\n    return 0 if total >= 50 else 5\n"
CONFIG = {
    "module": "fees.py",
    "rules": [
        {"function": "fee", "threshold": 50, "op": ">=", "then": 0, "otherwise": 5}
    ],
}


def receipt(checks=3, suite_tests=2, failed=()):
    return {"checks": checks, "suite_tests": suite_tests, "failed": list(failed)}


class ReviewContractTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name) / "base"
        self.head = Path(temp.name) / "head"
        for tree, text in [(self.base, SOURCE), (self.head, SOURCE.replace(">=", ">"))]:
            tree.mkdir()
            (tree / "fees.py").write_text(text, encoding="utf-8")

    def test_no_change_or_missing_module_abstains_without_execution(self):
        with patch("agent.engine.sandbox") as sandbox:
            for text in (SOURCE, None):
                with self.subTest(text=text):
                    path = self.head / "fees.py"
                    if text is None:
                        path.unlink()
                    else:
                        path.write_text(text, encoding="utf-8")
                    report = review(self.base, self.head, CONFIG)
                    self.assertEqual(report["state"], "abstained")
                    self.assertNotIn("patch", report)
                    sandbox.assert_not_called()

    def test_failing_baseline_passing_head_or_timeout_cannot_produce_a_patch(self):
        for replies in (
            [receipt(failed=["fee(50)"])],
            [receipt(), receipt()],
            [receipt(), {"error": "timeout"}],
        ):
            with (
                self.subTest(replies=replies),
                patch("agent.engine.sandbox", side_effect=replies) as run,
            ):
                report = review(self.base, self.head, CONFIG)
                self.assertEqual(report["state"], "abstained")
                self.assertNotIn("patch", report)
                self.assertEqual(report["attempts"], [])
                self.assertEqual(run.call_count, len(replies))

    def test_passing_candidate_with_reduced_coverage_is_rejected(self):
        for candidate in [receipt(checks=2), receipt(suite_tests=1)]:
            responses = [receipt(), receipt(failed=["fee(50)"]), candidate]
            with (
                self.subTest(candidate=candidate),
                patch("agent.engine.sandbox", side_effect=responses),
            ):
                report = review(self.base, self.head, CONFIG)
                self.assertEqual(report["state"], "abstained")
                self.assertEqual(len(report["attempts"]), 1)
                self.assertNotIn("patch", report)

    def test_candidate_that_changes_another_repeatable_input_is_rejected(self):
        def run(tree, plan):
            if "probes" not in plan:
                return receipt(failed=["fee(50)"]) if tree == self.head else receipt()
            observations = ["same"] * len(plan["probes"])
            if tree == self.head:
                observations[0] = "head mismatch"
            elif tree != self.base:
                observations[-1] = "different candidate mismatch"
            return {"observations": observations}

        with patch("agent.engine.sandbox", side_effect=run):
            report = review(self.base, self.head, CONFIG)
        self.assertEqual(report["state"], "abstained")
        self.assertNotIn("patch", report)
        self.assertEqual(report["behavior_check"]["head_mismatches"], [0])
        self.assertEqual(
            report["attempts"][0]["probe_mismatches"],
            [report["behavior_check"]["repeatable"] - 1],
        )
