"""Export a portable unittest file for the generated behavioral checks."""
import json


def export(plan):
    return '''"""Run inside an isolated checkout of the reviewed revision."""
import doctest
import importlib.util
import json
import sys
import unittest
from pathlib import Path

PLAN = json.loads(''' + repr(json.dumps(plan, ensure_ascii=True)) + ''')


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
'''
