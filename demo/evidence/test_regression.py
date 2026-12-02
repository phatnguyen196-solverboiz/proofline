"""Run inside an isolated checkout of the reviewed revision."""
import doctest
import importlib.util
import json
import sys
import unittest
from pathlib import Path

PLAN = json.loads('{"module": "demo/shipping.py", "suite": "tests", "groups": [[{"source": "shipping_fee(10)\\n", "want": "5\\n", "exc_msg": null, "options": {}}, {"source": "shipping_fee(100)\\n", "want": "0\\n", "exc_msg": null, "options": {}}]], "cases": [{"id": "shipping_fee(49)", "function": "shipping_fee", "input": 49, "expected": 5}, {"id": "shipping_fee(50)", "function": "shipping_fee", "input": 50, "expected": 0}, {"id": "shipping_fee(51)", "function": "shipping_fee", "input": 51, "expected": 0}]}')


class GeneratedRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(Path.cwd()))
        spec = importlib.util.spec_from_file_location("review_subject", PLAN["module"])
        cls.module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = cls.module
        spec.loader.exec_module(cls.module)

    def test_boundary_examples(self):
        for case in PLAN["cases"]:
            with self.subTest(case=case["id"]):
                result = getattr(self.module, case["function"])(case["input"])
                self.assertIs(type(result), type(case["expected"]))
                self.assertEqual(result, case["expected"])

    def test_documented_behavior(self):
        for index, group in enumerate(PLAN["groups"]):
            with self.subTest(group=index):
                runner = doctest.DocTestRunner(optionflags=doctest.ELLIPSIS | doctest.NORMALIZE_WHITESPACE)
                test = doctest.DocTest([doctest.Example(**e) for e in group],
                    dict(vars(self.module)), "generated", PLAN["module"], 0, "")
                self.assertEqual(runner.run(test).failed, 0)


if __name__ == "__main__":
    unittest.main()
