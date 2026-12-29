"""The faults put into a function to try its test on (#1706)."""

from __future__ import annotations

import ast

from body.validators.code_breaks import find_breaks


_SOURCE = '''
"""Ünïcode before the code moves byte offsets."""


def other(x):
    return x == 1


def pick(x, items):
    """Never broken: a text."""
    if x < 0:
        raise ValueError("neg — ative")
    try:
        y = int(x)
    except TypeError as exc:
        log(exc)
    except ValueError:
        return None
    if x is None: return False
    return [i for i in items if i != y]
'''


def _changes(source: str, symbol: str, limit: int = 99) -> list[str]:
    return [f"{b.line}: {b.change}" for b in find_breaks(source, symbol, limit)]


def test_the_order_is_fixed_failure_branches_first() -> None:
    assert _changes(_SOURCE, "pick") == [
        '12: `raise ValueError("neg — ative")` was removed',
        "16: the except branch no longer handles the error but raises it",
        "18: the result of the except branch `None` became `'broken'`",
        "19: the return value `False` was turned around",
        "11: the condition `x < 0` was turned around",
        "19: the condition `x is None` was turned around",
        "20: the condition `i != y` was turned around",
        "11: the comparison `x < 0` became `x <= 0`",
        "20: the return value `[i for i in items if i != y]` became `None`",
    ]


def test_every_break_is_one_change_in_valid_python() -> None:
    breaks = find_breaks(_SOURCE, "pick", 99)
    assert len({b.source for b in breaks}) == len(breaks)
    before = _SOURCE.splitlines()
    for broken in breaks:
        ast.parse(broken.source)
        after = broken.source.splitlines()
        assert len(after) == len(before)
        changed = [
            i for i, (a, b) in enumerate(zip(before, after, strict=True), 1) if a != b
        ]
        assert changed == [broken.line]


def test_the_limit_and_the_same_answer_every_time() -> None:
    assert _changes(_SOURCE, "pick", 3) == _changes(_SOURCE, "pick")[:3]
    assert find_breaks(_SOURCE, "pick", 6) == find_breaks(_SOURCE, "pick", 6)


def test_nothing_to_break() -> None:
    source = "def f(x):\n    x.append(1)\n\nclass A:\n    n: int = 1\n"
    assert find_breaks(source, "f", 6) == []
    assert find_breaks(source, "A", 6) == []
    assert find_breaks(source, "gone", 6) == []


def test_a_method_only_or_the_whole_class() -> None:
    source = (
        "class A:\n    def a(self):\n        return 1\n\n"
        "    async def b(self):\n        return 'x'\n"
    )
    assert _changes(source, "A.b") == ["6: the return value `'x'` became `'x_broken'`"]
    assert [b.line for b in find_breaks(source, "A", 6)] == [3, 6]


def test_a_generator_keeps_its_return_and_a_constant_loop_its_condition() -> None:
    source = "def g(xs):\n    while True:\n        yield xs\n        return 3\n"
    assert find_breaks(source, "g", 6) == []


def test_a_change_over_several_lines() -> None:
    source = (
        "def f(a, b):\n    if (\n        a\n        and b\n    ):\n        a = 2\n"
        "    return dict(\n        a=a,\n    )\n"
    )
    assert _changes(source, "f") == [
        "3: the condition `a and b` was turned around",
        "7: the return value `dict( a=a, )` became `None`",
    ]
