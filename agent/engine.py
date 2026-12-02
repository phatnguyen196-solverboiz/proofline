"""Bounded regression review. Host-side work only parses source and compares receipts."""

import ast
import difflib
import doctest
import io
import json
import operator
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import tokenize
import uuid

from .probes import make_probes

IMAGE = "python:3.14-slim"
ATTEMPTS = 4
OPERATORS = {
    "<": "<=",
    "<=": "<",
    ">": ">=",
    ">=": ">",
    "==": "!=",
    "!=": "==",
    "+": "-",
    "-": "+",
}


def test_plan(source, config):
    groups = []
    for item in ast.walk(ast.parse(source)):
        if isinstance(item, (ast.Module, ast.FunctionDef, ast.ClassDef)):
            doc = ast.get_docstring(item) or ""
            examples = doctest.DocTestParser().get_examples(doc)
            if examples:
                groups.append(
                    [
                        {
                            "source": e.source,
                            "want": e.want,
                            "exc_msg": e.exc_msg,
                            "options": {},
                        }
                        for e in examples
                        if not e.options.get(doctest.SKIP)
                    ]
                )
    cases = []
    for rule in config.get("rules", []):
        compare = {
            "<": operator.lt,
            "<=": operator.le,
            ">": operator.gt,
            ">=": operator.ge,
        }[rule["op"]]
        for delta in (-1, 0, 1):
            arg = rule["threshold"] + delta
            cases.append(
                {
                    "id": f"{rule['function']}({arg})",
                    "function": rule["function"],
                    "input": arg,
                    "expected": rule["then"]
                    if compare(arg, rule["threshold"])
                    else rule["otherwise"],
                }
            )
    return {
        "module": config["module"],
        "suite": config.get("suite"),
        "groups": groups,
        "cases": cases,
    }


def changed_lines(before, after):
    diff = difflib.SequenceMatcher(
        None, before.splitlines(), after.splitlines(), autojunk=False
    )
    return {
        n
        for tag, _, _, start, end in diff.get_opcodes()
        if tag != "equal"
        for n in range(start + 1, end + 1)
    }


def proposals(source, changed):
    lines = source.splitlines(keepends=True)
    results = []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        n, col = token.start
        if (
            n not in changed
            or token.type != tokenize.OP
            or token.string not in OPERATORS
        ):
            continue
        replacement = OPERATORS[token.string]
        modified = lines.copy()
        modified[n - 1] = (
            lines[n - 1][:col] + replacement + lines[n - 1][token.end[1] :]
        )
        results.append(
            ("".join(modified), f"Line {n}: change {token.string} to {replacement}")
        )
    # An ordered branch followed by its strict opposite leaves equal keys unhandled.
    # An unconditional fallback preserves support for objects implementing only __lt__.
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    for branch in ast.walk(tree):
        if not isinstance(branch, ast.If) or len(branch.orelse) != 1:
            continue
        other = branch.orelse[0]
        if not isinstance(other, ast.If) or other.orelse or other.lineno not in changed:
            continue
        left, right = branch.test, other.test
        if not all(
            isinstance(t, ast.Compare) and len(t.ops) == 1 for t in (left, right)
        ):
            continue
        if (type(left.ops[0]), type(right.ops[0])) not in (
            (ast.Lt, ast.Gt),
            (ast.Gt, ast.Lt),
        ):
            continue
        if ast.dump(left.left) != ast.dump(right.left) or ast.dump(
            left.comparators[0]
        ) != ast.dump(right.comparators[0]):
            continue
        line = lines[other.lineno - 1]
        if not re.fullmatch(r"\s*elif [^:#]+:\s*(?:#.*)?", line):
            continue
        modified = lines.copy()
        modified[other.lineno - 1] = (
            line[: len(line) - len(line.lstrip())] + "else:" + line.split(":", 1)[1]
        )
        results.insert(
            0,
            ("".join(modified), f"Line {other.lineno}: include equal keys in fallback"),
        )
    return results[:32]


def sandbox(snapshot, plan, seconds=12):
    """No host checkout, credential, Docker socket, or writable host mount in the container."""
    name = "proofline-" + uuid.uuid4().hex
    with tempfile.TemporaryDirectory() as tmp:
        plan_dir = Path(tmp)
        (plan_dir / "tests.json").write_text(json.dumps(plan), encoding="utf-8")
        os.chmod(plan_dir, 0o755)
        args = [
            "docker",
            "run",
            "--rm",
            "--name",
            name,
            "--pull",
            "never",
            "--network",
            "none",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--user",
            "65534:65534",
            "--cpus",
            "1",
            "--memory",
            "192m",
            "--memory-swap",
            "192m",
            "--pids-limit",
            "40",
            "--ulimit",
            "fsize=4194304:4194304",
            "--log-driver",
            "none",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=16m",
            "--workdir",
            "/src",
        ]
        for src, dest in [
            (snapshot, "/src"),
            (plan_dir, "/plan"),
            (Path(__file__).with_name("worker.py"), "/worker.py"),
            (Path(__file__).with_name("observe.py"), "/observe.py"),
        ]:
            args.extend(
                ["--mount", f"type=bind,source={src.resolve()},target={dest},readonly"]
            )
        args.extend([IMAGE, "python", "-IB", "/worker.py"])
        # Discard arbitrary process output beyond a small receipt.
        with tempfile.TemporaryFile() as output:
            proc = subprocess.Popen(
                args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
            )
            import threading

            def drain():
                while chunk := proc.stdout.read(8192):
                    output.write(chunk[: max(0, 8192 - output.tell())])

            reader = threading.Thread(target=drain, daemon=True)
            reader.start()
            try:
                code = proc.wait(timeout=seconds)
            except subprocess.TimeoutExpired:
                subprocess.run(
                    ["docker", "rm", "-f", name], capture_output=True, timeout=10
                )
                proc.kill()
                proc.wait()
                return {"error": "timeout"}
            finally:
                reader.join(timeout=2)
            output.seek(0)
            try:
                data = json.loads(output.read())
                if code or not isinstance(data, dict):
                    raise ValueError()
                if "error" in data:
                    return {"error": "module_or_runner_error"}
                if "probes" in plan:
                    observations = data.get("observations")
                    if not isinstance(observations, list) or len(observations) != len(
                        plan["probes"]
                    ):
                        raise ValueError()
                    if any(
                        v is not None
                        and (
                            not isinstance(v, str)
                            or not re.fullmatch(r"[0-9a-f]{24}", v)
                        )
                        for v in observations
                    ):
                        raise ValueError()
                    return {"observations": observations}
                valid = all(
                    type(data.get(k)) is int and data[k] >= 0
                    for k in ("checks", "suite_tests")
                )
                allowed = {
                    "existing-suite",
                    *(f"examples-{i}" for i in range(len(plan["groups"]))),
                    *(c["id"] for c in plan["cases"]),
                }
                if (
                    not valid
                    or not isinstance(data.get("failed"), list)
                    or any(f not in allowed for f in data["failed"])
                ):
                    raise ValueError()
                return data
            except (ValueError, TypeError):
                return {"error": "invalid_receipt"}


def passed(receipt):
    return "error" not in receipt and receipt["checks"] > 0 and not receipt["failed"]


def prepare_gate(base, head, diagnostic):
    probes = diagnostic["probes"]
    evidence = {"probes": probes, "repeatable": 0, "head_mismatches": []}
    gate = {"ready": False, "evidence": evidence}
    if len(probes) < 4:
        return gate
    baseline = sandbox(base, diagnostic).get("observations")
    repeat = sandbox(base, diagnostic).get("observations")
    if baseline is None or baseline != repeat:
        return gate
    valid = [i for i, v in enumerate(baseline) if v is not None]
    evidence["repeatable"] = len(valid)
    if len(valid) < 4:
        return gate
    original = sandbox(head, diagnostic).get("observations")
    if original is None:
        return gate
    evidence["head_mismatches"] = [i for i in valid if original[i] != baseline[i]]
    gate.update(ready=bool(evidence["head_mismatches"]), valid=valid, expected=baseline)
    return gate


def review(base, head, config, oracle=None, ranker=None):
    start = time.monotonic()
    report = {
        "state": "abstained",
        "stages": [],
        "attempts": [],
        "model_calls": 0,
        "module": config["module"],
        "api_cost_usd": 0,
    }

    def finish(reason):
        report.update(reason=reason, seconds=round(time.monotonic() - start, 3))
        return report

    path = config["module"]
    if not all((tree / path).is_file() for tree in (base, head)):
        return finish("Tracked module missing in one revision")
    before = (base / path).read_text(encoding="utf-8")
    after = (head / path).read_text(encoding="utf-8")
    if before == after:
        return finish("Tracked module unchanged")
    plan = test_plan(before if oracle is None else oracle, config)
    report["generated_tests"] = plan
    if not plan["cases"] and not any(plan["groups"]):
        return finish("No trusted behavioral examples")
    for label, tree in [("base", base), ("head", head)]:
        receipt = sandbox(tree, plan)
        report["stages"].append({"stage": label, **receipt})
        if label == "base" and not passed(receipt):
            return finish("Baseline could not establish a passing contract")
        if label == "head" and (receipt.get("error") or passed(receipt)):
            return finish("No reproducible assertion failure")
    candidates = proposals(after, changed_lines(before, after))
    if ranker and candidates:
        report.update(model_calls=1, api_cost_usd=None)
        candidates = ranker(candidates, report["stages"])
    gate = None
    with tempfile.TemporaryDirectory() as tmp:
        trial = Path(tmp) / "trial"
        shutil.copytree(head, trial)
        os.chmod(Path(tmp), 0o755)
        for source, label in candidates[:ATTEMPTS]:
            (trial / path).write_text(source, encoding="utf-8")
            receipt = sandbox(trial, plan)
            report["attempts"].append({"change": label, **receipt})
            if (
                passed(receipt)
                and receipt["checks"] == report["stages"][0]["checks"]
                and receipt["suite_tests"] >= report["stages"][0]["suite_tests"]
            ):
                if gate is None:
                    probes = make_probes(plan, before)
                    diagnostic = {"module": path, "probes": probes}
                    gate = prepare_gate(base, head, diagnostic)
                    report["behavior_check"] = gate["evidence"]
                    if not gate["ready"]:
                        return finish("Insufficient repeatable behavioral evidence")
                observed = sandbox(trial, diagnostic).get("observations", [])
                differences = [
                    i
                    for i in gate["valid"]
                    if i >= len(observed) or observed[i] != gate["expected"][i]
                ]
                report["attempts"][-1]["probe_mismatches"] = differences
                if differences:
                    continue
                report.update(
                    state="verified",
                    patch="".join(
                        difflib.unified_diff(
                            after.splitlines(True),
                            source.splitlines(True),
                            "a/" + path,
                            "b/" + path,
                        )
                    ),
                )
                return finish(
                    "Failing head and passing candidate reproduced in separate containers"
                )
    return finish("No verified patch within the candidate budget")
