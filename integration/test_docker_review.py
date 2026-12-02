"""Exercise the shipped CLI with real Git revisions, Docker workers and exported tests."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class DockerReviewTests(unittest.TestCase):
    def test_boundary_regression_produces_a_replayable_patch_for_the_exact_head(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "subject"
            repo.mkdir()
            evidence = root / "evidence"
            env = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONUTF8": "1"}

            def cmd(*args, check=True):
                return subprocess.run(
                    args,
                    cwd=repo,
                    env=env,
                    check=check,
                    capture_output=True,
                    text=True,
                    timeout=180,
                )

            cmd("git", "init", "-q")
            cmd("git", "config", "user.name", "Fixture")
            cmd("git", "config", "user.email", "fixture@example.invalid")
            (repo / "proofline.json").write_text(
                json.dumps(
                    {
                        "module": "fees.py",
                        "suite": "tests",
                        "rules": [
                            {
                                "function": "fee",
                                "threshold": 50,
                                "op": ">=",
                                "then": 0,
                                "otherwise": 5,
                            }
                        ],
                    }
                )
            )
            source = "def fee(n):\n    return 0 if n >= 50 else 5\n"
            module = repo / "fees.py"
            module.write_text(source)
            (repo / "tests").mkdir()
            (repo / "tests/test_fees.py").write_text(
                "import unittest\nfrom fees import fee\n\nclass Fees(unittest.TestCase):\n"
                "    def test_small_order(self):\n        self.assertEqual(fee(8), 5)\n"
            )
            cmd("git", "add", ".")
            cmd("git", "commit", "-qm", "Base policy")
            base = cmd("git", "rev-parse", "HEAD").stdout.strip()
            module.write_text(source.replace(">=", ">"))
            cmd("git", "commit", "-qam", "Change delivery boundary")
            head = cmd("git", "rev-parse", "HEAD").stdout.strip()

            cmd(
                sys.executable,
                "-m",
                "agent.cli",
                "--base",
                base,
                "--head",
                head,
                "--out",
                str(evidence),
            )
            report = json.loads((evidence / "review.json").read_text())
            self.assertEqual(report["state"], "verified", report)
            self.assertEqual((report["base"], report["head"]), (base, head))
            self.assertEqual(report["model_calls"], 0)
            self.assertEqual([s["failed"] for s in report["stages"]], [[], ["fee(50)"]])
            self.assertEqual([s["suite_tests"] for s in report["stages"]], [1, 1])
            self.assertGreaterEqual(report["behavior_check"]["repeatable"], 4)
            self.assertTrue(report["behavior_check"]["head_mismatches"])
            self.assertEqual(report["attempts"][-1]["probe_mismatches"], [])
            self.assertIn(head, (evidence / "review.md").read_text())

            exported = str(evidence / "test_regression.py")
            before = cmd(sys.executable, exported, check=False)
            self.assertEqual(before.returncode, 1)
            self.assertIn("fee(50)", before.stderr)
            patch_file = root / "review.diff"
            patch_file.write_text(report["patch"])
            cmd("git", "apply", "--check", str(patch_file))
            cmd("git", "apply", str(patch_file))
            self.assertEqual(module.read_text(), source)
            cmd(sys.executable, exported)
