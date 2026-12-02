"""Runs exclusively inside the disposable container; its stdout is a small receipt."""

import contextlib
import doctest
import importlib.util
import io
import json
import os
import random
from pathlib import Path
import sys
import unittest


def run():
    random.seed(412)
    plan = json.loads(Path("/plan/tests.json").read_text())
    sys.path.insert(0, "/src")
    path = Path("/src") / plan["module"]
    spec = importlib.util.spec_from_file_location("review_subject", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    if "probes" in plan:
        # This path is a separate read-only mount controlled by the reviewer.
        helper_spec = importlib.util.spec_from_file_location(
            "proofline_observer", "/observe.py"
        )
        observer = importlib.util.module_from_spec(helper_spec)
        helper_spec.loader.exec_module(observer)
        return {"observations": observer.observe(module, plan["probes"])}
    failed = []
    checks = 0
    # A fresh globals dictionary per docstring preserves multi-step examples.
    for group_index, group in enumerate(plan["groups"]):
        runner = doctest.DocTestRunner(
            optionflags=doctest.ELLIPSIS | doctest.NORMALIZE_WHITESPACE
        )
        examples = [doctest.Example(**example) for example in group]
        test = doctest.DocTest(
            examples, dict(vars(module)), "generated", str(path), 0, ""
        )
        result = runner.run(test, out=lambda _: None)
        checks += result.attempted
        if result.failed:
            failed.append("examples-" + str(group_index))
    for case in plan["cases"]:
        checks += 1
        try:
            value = getattr(module, case["function"])(case["input"])
            if type(value) is not type(case["expected"]) or value != case["expected"]:
                failed.append(case["id"])
        except Exception:
            failed.append(case["id"])
    suite_count = 0
    if plan["suite"]:
        suite = unittest.defaultTestLoader.discover("/src/" + plan["suite"])
        result = unittest.TestResult()
        suite.run(result)
        suite_count = result.testsRun
        if not suite_count or not result.wasSuccessful():
            failed.append("existing-suite")
    return {"checks": checks, "suite_tests": suite_count, "failed": failed}


if __name__ == "__main__":
    try:
        with (
            open(os.devnull, "w") as sink,
            contextlib.redirect_stdout(sink),
            contextlib.redirect_stderr(sink),
        ):
            receipt = run()
    except BaseException as error:
        receipt = {"error": type(error).__name__}
    print(json.dumps(receipt))
