# src/body/validators/guessed_names.py

"""Names an AI repair looks up instead of calling (#1690).

``getattr(obj, "a_guess", None)`` and ``hasattr`` hide a name that may not exist
from mypy, from the audit and from tests with stand-ins, which have every
attribute. A direct call to a name that does not exist is found by mypy. So a
repair may not bring in more such lookups than the file had.
"""

from __future__ import annotations

import ast
from collections import Counter


_LOOKUPS = ("getattr", "hasattr")


# ID: 96558d92-5997-4df6-aa21-d20a58717b2e
def find_new_lookups(original: str, repaired: str) -> list[str]:
    """The ``getattr`` and ``hasattr`` calls that *repaired* added, as written;
    empty when it holds no more of them than *original*. Both texts must be
    valid Python."""
    before, after = _lookups(original), _lookups(repaired)
    if after.total() <= before.total():
        return []
    return sorted((after - before).elements())


def _lookups(source: str) -> Counter[str]:
    return Counter(
        ast.unparse(node)
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in _LOOKUPS
    )
