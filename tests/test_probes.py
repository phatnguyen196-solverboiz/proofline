from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from agent.engine import prepare_gate, proposals, test_plan
from agent.observe import observe
from agent.probes import make_probes


class BehaviorCheckTests(TestCase):
    def test_different_window_sizes_and_iterator_inputs(self):
        source = '''def smooth(values, width):
    """An example.
    >>> list(smooth(iter([3, 1, 4]), 2))
    [3, 1, 4]
    """
    return values
'''
        config = {"module": "example.py"}
        plan = test_plan(source, config)
        inputs = make_probes(plan, source)
        self.assertEqual(inputs, make_probes(plan, source))
        self.assertLessEqual(len(inputs), 64)
        self.assertGreater(len({p["args"][1]["value"] for p in inputs}), 3)
        self.assertTrue(all(p["args"][0]["wrapper"] == "iter" for p in inputs))

    def test_distinguishes_in_place_changes_and_return_types(self):
        probes = [{"function": "f", "args": [{"value": [2, 1], "wrapper": None}]}]
        unchanged = observe(SimpleNamespace(f=lambda xs: None), probes)
        changed = observe(SimpleNamespace(f=lambda xs: xs.sort()), probes)
        self.assertNotEqual(unchanged, changed)
        self.assertEqual(probes[0]["args"][0]["value"], [2, 1])
        self.assertNotEqual(
            observe(SimpleNamespace(f=lambda xs: 0), probes),
            observe(SimpleNamespace(f=lambda xs: False), probes),
        )

    def test_changed_ordered_fallback_is_a_candidate(self):
        source = "if a < b:\n    x()\nelif a > b:\n    y()\n"
        candidates = proposals(source, {3})
        self.assertIn("else:", candidates[0][0])
        self.assertFalse(any("else:" in s for s, _ in proposals(source, {1})))

    def test_unstable_or_nondiscriminating_inputs_block_publication(self):
        plan = {"probes": list(range(4))}

        def receipt(*values):
            return {"observations": list(values)}

        stable = receipt("a", "b", "c", "d")
        for readouts in [
            [stable, receipt("a", "x", "c", "d")],
            [stable, stable, stable],
            [stable, stable, {"error": "timeout"}],
        ]:
            with patch("agent.engine.sandbox", side_effect=readouts):
                self.assertFalse(prepare_gate(None, None, plan)["ready"])
        with patch(
            "agent.engine.sandbox",
            side_effect=[stable, stable, receipt("a", "x", "c", "d")],
        ):
            result = prepare_gate(None, None, plan)
            self.assertTrue(result["ready"])
            self.assertEqual(result["evidence"]["head_mismatches"], [1])
