# src/shared/infrastructure/context/providers/used_imports.py
"""
The import lines of a file that one piece of its code uses (#1698).

A prompt that shows a single function leaves out the top of the file, so the AI
has to guess where the names in it come from. Read with ``ast`` and ``symtable``:
nothing is imported or run.
"""

from __future__ import annotations

import ast
import symtable
from collections.abc import Iterator


# ID: 9e2b7c40-5d1f-4a86-b3c9-6f0a8d2e7b15
def select_used_imports(source: str, code: str) -> str:
    """The imports of *source* that *code*, a part of it, uses.

    Each statement is kept as the file has it; a name *code* does not use is left
    out of it. An import that only the type checker sees stays under
    ``if TYPE_CHECKING:``, because the module does not have that name when it runs.
    Imports inside *code* are not repeated. Empty when it uses none.

    Raises SyntaxError when *source* or *code* is not Python."""
    used = _names_from_outside(code)
    normal: list[str] = []
    typing_only: list[str] = []
    for node, for_types in _module_imports(ast.parse(source).body):
        line = _only_used(node, used)
        if line is not None:
            (typing_only if for_types else normal).append(line)
    if typing_only:
        normal += ["if TYPE_CHECKING:", *(f"    {line}" for line in typing_only)]
    return "\n".join(normal)


def _names_from_outside(code: str) -> set[str]:
    """Names *code* reads and does not define itself, per scope: a parameter that
    has the name of an import is not that import."""
    names: set[str] = set()
    tables = [symtable.symtable(code, "<code>", "exec")]
    while tables:
        table = tables.pop()
        tables += table.get_children()
        names |= {
            symbol.get_name()
            for symbol in table.get_symbols()
            if symbol.is_referenced()
            and (table.get_type() == "module" or symbol.is_global())
        }
    return names


def _module_imports(
    body: list[ast.stmt], for_types: bool = False
) -> Iterator[tuple[ast.Import | ast.ImportFrom, bool]]:
    """Every import at module level, those under ``if`` and ``try`` included."""
    for node in body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            yield node, for_types
        elif isinstance(node, ast.If):
            typed = for_types or ast.unparse(node.test).endswith("TYPE_CHECKING")
            yield from _module_imports(node.body, typed)
            yield from _module_imports(node.orelse, for_types)
        elif isinstance(node, ast.Try):
            for part in (node.body, node.orelse, node.finalbody):
                yield from _module_imports(part, for_types)
            for handler in node.handlers:
                yield from _module_imports(handler.body, for_types)


def _only_used(node: ast.Import | ast.ImportFrom, used: set[str]) -> str | None:
    kept = [
        alias
        for alias in node.names
        if (alias.asname or alias.name.split(".")[0]) in used
    ]
    if not kept:
        return None
    if isinstance(node, ast.Import):
        return ast.unparse(ast.Import(names=kept))
    return ast.unparse(ast.ImportFrom(module=node.module, names=kept, level=node.level))
