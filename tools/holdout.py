"""Post-selection challenges for the three suggestions from the first measured replay."""
from itertools import product
from random import Random


def challenges(pr):
    cases = []
    if pr == 15492:
        values = [2, 9, 4, 11, 1, 5, 7]
        for width in (1, 2, 3, 4, 5):
            history = []
            for i, x in enumerate(values):
                previous = history[-1] if history else x
                alpha = 2 / (1 + width)
                if i == 0 or width == 1:
                    history.append(x)
                elif i <= width:
                    history.append((previous + x) / 2)
                else:
                    history.append(alpha * x + (1-alpha)*previous)
            expr = f"list(exponential_moving_average(iter({values}), {width})) == {history}"
            cases.append((expr, "True"))
    if pr in (15380, 15381):
        fn = "flash_sort" if pr == 15380 else "tree_sort"
        rng = Random(412)
        samples = [list(t) for n in range(1,6) for t in product((-1, 0, 2), repeat=n)]
        samples += [[rng.randrange(-5, 6) for _ in range(20)] for _ in range(25)]
        for values in samples:
            cases.append((f"list({fn}({values})) == {sorted(values)}", "True"))
        if pr == 15381:
            # The upstream Comparable protocol promises only __lt__.
            cases.append(("Item = type('Item', (), {'__lt__': lambda self, other: False})", ""))
            cases.append(("len(list(tree_sort([Item(), Item()])))", "2"))
    return [{"source": expr + "\n", "want": answer + "\n" if answer else "",
             "exc_msg": None, "options": {}} for expr,answer in cases]
