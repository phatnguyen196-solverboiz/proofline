"""Derive bounded differential inputs from trusted example calls and policy thresholds."""

import ast
import itertools
import json
import random

LIMIT = 64


def argument(node):
    wrapper = None
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        if (
            node.func.id not in {"iter", "tuple", "list"}
            or len(node.args) != 1
            or node.keywords
        ):
            raise ValueError("Unsupported wrapper")
        wrapper = node.func.id
        node = node.args[0]
    value = ast.literal_eval(node)
    if isinstance(value, tuple):
        wrapper = wrapper or "tuple"
        value = list(value)
    if type(value) not in (int, float, list, str, bool):
        raise ValueError("Unsupported argument")
    if isinstance(value, list) and (
        len(value) > 64 or not all(type(x) in (float, int, str) for x in value)
    ):
        raise ValueError("Unsupported sequence")
    if wrapper and not isinstance(value, list):
        raise ValueError("Unsupported wrapped value")
    return {"value": value, "wrapper": wrapper}


def seeds(plan, source):
    module = ast.parse(source)
    names = {n.name for n in module.body if isinstance(n, ast.FunctionDef)}
    for case in plan["cases"]:
        yield case["function"], [{"value": case["input"], "wrapper": None}]
    for group in plan["groups"]:
        for example in group:
            try:
                expressions = ast.parse(example["source"])
            except SyntaxError:
                continue
            for call in ast.walk(expressions):
                if not isinstance(call, ast.Call) or not isinstance(
                    call.func, ast.Name
                ):
                    continue
                if (
                    call.func.id not in names
                    or call.keywords
                    or not 1 <= len(call.args) <= 4
                ):
                    continue
                try:
                    args = [argument(n) for n in call.args]
                except (ValueError, TypeError, SyntaxError):
                    continue
                yield call.func.id, args


def variations(name, args, ordering_protocol):
    yield {"function": name, "args": args}
    rng = random.Random(7427)
    for i, arg in enumerate(args):
        v = arg["value"]
        if type(v) is int:
            values = [v - 1, v + 1, v - 2, v + 2, 0, 1, 2, 3, 4, 8]
        elif isinstance(v, list):
            values = [[], v[:1], v[:2] * 2, v[::-1], v + v[:2]]
            if all(type(x) in (int, float) for x in v):
                values += [
                    [rng.randrange(-3, 5) for _ in range(n)] for n in (3, 7, 13, 24)
                ]
                if ordering_protocol:
                    # Exercise the documented comparison protocol using distinct equal-key objects.
                    yield {
                        "function": name,
                        "args": [
                            *args[:i],
                            {"value": [1, 0, 1, 2], "wrapper": "lt_only"},
                            *args[i + 1 :],
                        ],
                    }
        elif isinstance(v, str):
            values = ["", v[:1], v[::-1], v + v]
        else:
            continue
        for value in values:
            yield {
                "function": name,
                "args": [*args[:i], {**arg, "value": value}, *args[i + 1 :]],
            }


def make_probes(plan, source):
    # A protocol explicitly declaring __lt__ makes less-than-only values meaningful.
    protocol = any(
        isinstance(c, ast.ClassDef)
        and any(
            ast.unparse(b).split("[")[0].split(".")[-1] == "Protocol" for b in c.bases
        )
        and {
            m.name
            for m in c.body
            if isinstance(m, ast.FunctionDef) and m.name.startswith("__")
        }
        == {"__lt__"}
        for c in ast.parse(source).body
    )
    generators = []
    distinct = set()
    for name, args in seeds(plan, source):
        key = json.dumps([name, args], sort_keys=True)
        if key not in distinct:
            distinct.add(key)
            generators.append(variations(name, args, protocol))
        if len(generators) == 16:
            break
    output = []
    distinct.clear()
    for batch in itertools.zip_longest(*generators):
        for probe in batch:
            if probe is None:
                continue
            key = json.dumps(probe, sort_keys=True)
            if key not in distinct:
                distinct.add(key)
                output.append(probe)
                if len(output) == LIMIT:
                    return output
    return output
