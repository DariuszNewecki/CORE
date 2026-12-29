# src/shared/utils/lost_symbols.py

"""Which public names one version of a Python file defines and another lost.

Wider than public_symbols.py, which lists what a test should cover: a function
defined under an ``if`` or inside another one can be lost too.
"""

from __future__ import annotations

import ast


# ID: 27a84a05-3858-4480-8f3a-52b07313fc5e
def lost_public_symbols(original_source: str, current_source: str) -> list[str]:
    """The public functions, classes and methods of the first text that the
    second no longer defines, sorted. Raises SyntaxError when one of the texts
    is not Python."""
    return sorted(_public_symbols(original_source) - _public_symbols(current_source))


def _public_symbols(source: str) -> set[str]:
    """The public class and function names in *source*, a method as
    ``Class.method``: by its bare name, a lost method would be hidden by any
    other symbol of that name in the file."""
    symbols: set[str] = set()

    def _collect(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                # Ignore private symbols and dunder methods
                if not child.name.startswith("_"):
                    symbols.add(f"{prefix}{child.name}")
                _collect(child, f"{prefix}{child.name}.")
            else:
                _collect(child, prefix)

    _collect(ast.parse(source), "")
    return symbols
