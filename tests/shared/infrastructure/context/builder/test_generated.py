from __future__ import annotations

import ast

from shared.infrastructure.context.builder import ScopeTracker


# ID: 5ec0bfdc-0b71-421f-891f-215d5e2b8360
def test_ScopeTracker():
    source = (
        "class Foo:\n"
        '    """Foo docstring."""\n'
        "\n"
        "    def bar(self, x):\n"
        '        """Bar docstring."""\n'
        "        return x\n"
        "\n"
        "async def baz():\n"
        "    return 42\n"
    )

    tracker = ScopeTracker(source)
    tree = ast.parse(source)
    tracker.visit(tree)

    names = [s["name"] for s in tracker.symbols]
    assert names == ["Foo", "bar", "baz"]

    by_name = {s["name"]: s for s in tracker.symbols}

    foo = by_name["Foo"]
    assert foo["qualname"] == "Foo"
    assert foo["signature"] == "class Foo:"
    assert foo["docstring"] == "Foo docstring."
    assert "class Foo:" in foo["code"]

    bar = by_name["bar"]
    assert bar["qualname"] == "Foo.bar"
    assert bar["signature"].strip() == "def bar(self, x):"
    assert bar["docstring"] == "Bar docstring."
    assert "return x" in bar["code"]

    baz = by_name["baz"]
    assert baz["qualname"] == "baz"
    assert baz["signature"].strip() == "async def baz():"
    assert baz["docstring"] == ""
    assert "return 42" in baz["code"]

    assert tracker.stack == []
