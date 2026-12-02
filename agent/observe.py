"""Container-only observations. Return bounded digests of successful, serializable behavior."""

import hashlib
import itertools
import json
from collections.abc import Iterator


class OrderedItem:
    def __init__(self, key, position):
        self.key = key
        self.position = position

    def __lt__(self, other):
        return self.key < other.key


def canonical(value, depth=0):
    if depth > 6:
        raise ValueError("Deep result")
    if isinstance(value, OrderedItem):
        return ["item", value.key, value.position]
    if isinstance(value, Iterator):
        value = list(itertools.islice(value, 130))
        return ["iterator", canonical(value, depth + 1)]
    if type(value) in (bool, int, float, str, type(None)):
        if isinstance(value, str) and len(value) > 1024:
            raise ValueError("Long result")
        return [type(value).__name__, value]
    if type(value) in (list, tuple) and len(value) <= 128:
        return [type(value).__name__, [canonical(x, depth + 1) for x in value]]
    raise ValueError("Unsupported result")


def materialize(arg):
    value = arg["value"]
    if isinstance(value, list):
        value = value.copy()
    if arg["wrapper"] == "lt_only":
        return [OrderedItem(k, i) for i, k in enumerate(value)]
    if arg["wrapper"] == "tuple":
        return tuple(value)
    if arg["wrapper"] == "iter":
        return iter(value)
    return value


def observe(module, probes):
    fingerprints = []
    for probe in probes:
        try:
            args = [materialize(x) for x in probe["args"]]
            result = canonical(getattr(module, probe["function"])(*args))
            mutable = [canonical(x) for x in args if isinstance(x, list)]
            payload = json.dumps(
                [result, mutable], allow_nan=False, separators=(",", ":")
            ).encode()
            fingerprints.append(hashlib.sha256(payload).hexdigest()[:24])
        except Exception:
            fingerprints.append(None)
    return fingerprints
