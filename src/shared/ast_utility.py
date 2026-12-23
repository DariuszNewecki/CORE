# src/shared/ast_utility.py

"""
Utility functions for working with Python AST (Abstract Syntax Trees).

Provides helpers to parse, inspect, and analyze Python source code at the
AST level. Includes visitors for extracting function calls, base classes,
docstrings, parameters, metadata tags, and a robust structural hash that is
insensitive to docstrings and whitespace.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import logging
import re
import uuid
from dataclasses import dataclass
from typing import cast


logger = logging.getLogger(__name__)


# --- THIS IS THE NEW, ROBUST HELPER FUNCTION ---
# ID: 0e3a0a90-b772-49f8-bc59-fe5b89f49dfd
def find_definition_line(
    node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef, source_lines: list[str]
) -> int:
    """
    Finds the actual line number of the 'def' or 'class' keyword,
    skipping over any decorators.
    """
    if not node.decorator_list:
        return node.lineno

    # The line number of the last decorator
    last_decorator_line = (
        node.decorator_list[-1].end_lineno or node.decorator_list[-1].lineno
    )

    # Search for "def" or "class" from the last decorator onwards
    for i in range(last_decorator_line - 1, len(source_lines)):
        line = source_lines[i].strip()
        if (
            line.startswith(f"def {node.name}")
            or line.startswith(f"async def {node.name}")
            or line.startswith(f"class {node.name}")
        ):
            return i + 1  # Return 1-based line number

    return node.lineno  # Fallback


@dataclass
# ID: 8a5d3394-7880-4d00-9276-fb1d248a34c6
class SymbolIdResult:
    """Holds the result of finding a symbol's ID and definition line."""

    has_id: bool
    uuid: str | None = None
    id_tag_line_num: int | None = None
    definition_line_num: int = 0


# ID: 6a3b9d5c-1f8e-4b2a-9c7d-8e5f4a3b2c1d
def find_symbol_id_and_def_line(
    node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef, source_lines: list[str]
) -> SymbolIdResult:
    """
    Finds the actual definition line and ID tag for a symbol, correctly skipping decorators.
    """
    definition_line = find_definition_line(node, source_lines)

    # The ID tag should be on the line immediately preceding the definition line
    tag_line_index = definition_line - 2

    if 0 <= tag_line_index < len(source_lines):
        line_above = source_lines[tag_line_index].strip()
        match = re.search(r"#\s*ID:\s*([0-9a-fA-F\-]+)", line_above)
        if match:
            found_uuid = match.group(1)
            try:
                # Validate it's a proper UUID
                uuid.UUID(found_uuid)
                return SymbolIdResult(
                    has_id=True,
                    uuid=found_uuid,
                    id_tag_line_num=tag_line_index + 1,
                    definition_line_num=definition_line,
                )
            except ValueError:
                pass  # Invalid UUID format, treat as no ID

    return SymbolIdResult(has_id=False, definition_line_num=definition_line)


_ID_TAG_RE = re.compile(r"^\s*# ID:\s*[0-9a-fA-F\-]+\s*$")
_SYMBOL_KEYWORDS = ("def ", "async def ", "class ")


# ID: 157d0bb8-02d5-444f-8079-18132bbac160
def is_symbol_id_tag(line: str) -> bool:
    """True if ``line`` is a ``# ID: <hex-uuid>`` comment and nothing else."""
    return bool(_ID_TAG_RE.match(line))


# ID: b55640a0-5445-4c1c-8921-8ea38000b752
def find_orphan_id_lines(source: str) -> list[tuple[int, str]]:
    """Return ``(line_number, text)`` for every ``# ID:`` line that annotates nothing.

    An anchor is attached only when the very next line opens a ``def`` /
    ``async def`` / ``class``. Anything else -- a blank line, a decorator, a
    file-level stray -- makes it an orphan. This is the single definition of
    "orphan" shared by the ``linkage.no_orphan_ids`` audit check (Mind) and
    the cleanup phase of ``fix.ids`` (Body), so the gate and the fixer cannot
    disagree. Public and private symbols alike: the question is whether the
    anchor annotates a symbol, not whether the symbol needed one.

    Line numbers are 1-based; text is the line without its newline.
    """
    lines = source.split("\n")
    attached: set[int] = set()
    for i, line in enumerate(lines):
        if line.lstrip().startswith(_SYMBOL_KEYWORDS) and i > 0:
            if is_symbol_id_tag(lines[i - 1]):
                attached.add(i - 1)
    return [
        (i + 1, line)
        for i, line in enumerate(lines)
        if is_symbol_id_tag(line) and i not in attached
    ]


@dataclass
# ID: afbec0f8-a6dc-46f6-8fc9-a149ca990964
class ShadowedSymbol:
    """A public symbol lacking an anchor whose nearest anchor above is an orphan."""

    name: str
    definition_line: int
    orphan_line: int


def _orphan_shadowing(
    node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
    def_line: int,
    lines: list[str],
    orphan_linenos: set[int],
) -> int | None:
    """Return the orphan anchor line that most plausibly belongs to ``node``.

    Either an orphan inside the symbol's own span (between its first
    decorator and the def line -- e.g. an anchor followed by a blank line),
    or one reached by walking upward from the span over blank lines and
    ordinary comments only. Any other line ends the search. 1-based.
    """
    span_start = min((d.lineno for d in node.decorator_list), default=def_line)
    inside = [n for n in orphan_linenos if span_start <= n < def_line]
    if inside:
        return max(inside)
    i = span_start - 1
    while i >= 1:
        if i in orphan_linenos:
            return i
        stripped = lines[i - 1].strip()
        if stripped and not stripped.startswith("#"):
            return None
        i -= 1
    return None


# ID: 51716589-7d06-4edc-8112-71bae52f1720
def find_orphan_shadowed_symbols(source: str) -> list[ShadowedSymbol]:
    """Public symbols that must NOT be handed a fresh ``# ID:``.

    Each has no anchor of its own, but an orphaned anchor sits directly
    above it (across blank lines, comments or its decorator span). That
    anchor is almost certainly the symbol's own identity, split from it;
    regenerating would discard it. linkage.no_orphan_ids wants the anchor
    re-attached by a human, so every ID-assigning site -- fix.ids, the
    finding handler, FileHandler's write-time injection -- consults this
    one function and leaves such symbols alone. Unparseable source yields
    an empty list (callers gate on syntax separately).
    """
    orphan_linenos = {n for n, _ in find_orphan_id_lines(source)}
    if not orphan_linenos:
        return []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    lines = source.split("\n")
    shadowed: list[ShadowedSymbol] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if node.name.startswith("_"):
            continue
        result = find_symbol_id_and_def_line(node, lines)
        if result.has_id:
            continue
        orphan = _orphan_shadowing(
            node, result.definition_line_num, lines, orphan_linenos
        )
        if orphan is not None:
            shadowed.append(
                ShadowedSymbol(node.name, result.definition_line_num, orphan)
            )
    return shadowed


# --- END OF NEW HELPER FUNCTION ---


# ---------------------------------------------------------------------------
# Basic extractors
# ---------------------------------------------------------------------------


# ID: 79ccf26e-3710-4802-9ccb-29423f545e45
def extract_docstring(node: ast.AST) -> str | None:
    """Extract the docstring from the given AST node if it exists."""
    # FIXED: Added type guard to satisfy MyPy's strict type checking for ast.get_docstring
    if isinstance(
        node, (ast.AsyncFunctionDef, ast.FunctionDef, ast.ClassDef, ast.Module)
    ):
        return ast.get_docstring(node)
    return None


# ID: 79024211-279d-40af-91c3-679d5afdcf9f
def extract_base_classes(node: ast.ClassDef) -> list[str]:
    """Return a list of base class names for the given class node."""
    bases: list[str] = []
    for base in node.bases:
        if isinstance(base, ast.Name):
            bases.append(base.id)
        elif isinstance(base, ast.Attribute):
            # e.g. module.Class — capture best-effort dotted path
            left = None
            if isinstance(base.value, ast.Name):
                left = base.value.id
            elif isinstance(base.value, ast.Attribute):
                # fallback: last attribute segment
                left = base.value.attr
            bases.append(f"{left}.{base.attr}" if left else base.attr)
    return bases


# ID: 502f4096-53ca-49d8-b3e4-ec7a075b0881
def extract_parameters(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    """Extract parameter names from a function (or async function) definition node."""
    if not hasattr(node, "args") or node.args is None:
        return []
    return [arg.arg for arg in getattr(node.args, "args", [])]


# ID: d73a2936-68f4-4dc4-b6ef-db6188740683
class FunctionCallVisitor(ast.NodeVisitor):
    """
    Visitor that collects names of functions or methods being called.

    - `calls` preserves order and allows duplicates (for frequency / sequence analysis).
    - Use `set(calls)` if you only care about distinct function names.
    """

    # ID: e01591d8-894d-4027-9141-f2a56a3367a4
    def __init__(self) -> None:
        self.calls: list[str] = []

    # ID: 058cdef2-bbfa-4272-a257-a67eaab9c226
    def visit_Call(self, node: ast.Call) -> None:
        """Record the called function/method name, then continue traversal."""
        if isinstance(node.func, ast.Name):
            self.calls.append(node.func.id)
        elif isinstance(node.func, ast.Attribute):
            self.calls.append(node.func.attr)

        self.generic_visit(node)


# ---------------------------------------------------------------------------
# Metadata parsing (used by knowledge discovery)
# ---------------------------------------------------------------------------


# ID: 5f4a3e52-b52a-49ac-aa37-a5201376979f
def parse_metadata_comment(node: ast.AST, source_lines: list[str]) -> dict[str, str]:
    """Returns a dict like {'capability': 'domain.key'} when present; otherwise empty dict."""
    lineno = getattr(node, "lineno", None)
    if lineno is not None and lineno > 1:
        line = source_lines[lineno - 2].strip()
        if line.startswith("#") and "CAPABILITY:" in line.upper():
            try:
                # split on the first colon to preserve values containing colons
                _prefix, value = line.split(":", 1)
                return {"capability": value.strip()}
            except ValueError:
                pass
    return {}


# ---------------------------------------------------------------------------
# Structural hashing (canonical implementation lives here)
# ---------------------------------------------------------------------------


def _strip_docstrings(node: ast.AST) -> ast.AST:
    """Remove leading docstring expressions from modules/classes/functions."""
    if isinstance(
        node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    ):
        if (
            getattr(node, "body", None)
            and len(node.body) > 0
            and isinstance(node.body[0], ast.Expr)
        ):
            first_expr = node.body[0]
            if isinstance(
                getattr(first_expr, "value", None), ast.Constant
            ) and isinstance(first_expr.value.value, str):  # type: ignore
                node.body = node.body[1:]

    for child in ast.iter_child_nodes(node):
        _strip_docstrings(child)

    return node


# ID: 1b0ec762-579f-4b3d-93eb-c88e42253c54
def calculate_structural_hash(node: ast.AST) -> str:
    """Calculate a stable structural hash for an AST node.

    The hash is:
      - insensitive to docstrings (they are stripped)
      - insensitive to whitespace and newlines
    """
    try:
        # FIXED: Cast the parse result to Module to satisfy attribute lookups
        normalized = cast(ast.Module, ast.parse(ast.unparse(node)))
        normalized = cast(ast.Module, _strip_docstrings(normalized))
        structural = ast.unparse(normalized).replace("\n", "").replace(" ", "")
        return hashlib.sha256(structural.encode("utf-8")).hexdigest()
    except Exception:
        # Fallback: never block callers on hashing
        try:
            fallback = ast.unparse(node)
        except Exception:
            fallback = repr(node)
        logger.exception("Structural hash computation failed; using fallback hash.")
        return hashlib.sha256(fallback.encode("utf-8")).hexdigest()


# ID: 6ca3e58a-deda-4cd8-b9fa-d9909235e218
def normalize_ast(node: ast.AST) -> str:
    """
    Return a deterministic string representation of an AST node.
    Docstrings are erased, variable names replaced with v0, v1...
    Used to detect structural duplicates.
    """

    # ID: 3b00bddc-d6d8-4e55-b2fa-aadb989ebcc1
    class Normalizer(ast.NodeTransformer):
        def __init__(self):
            self._var_counter = 0
            self._var_map = {}

        # ID: ba8ec44b-1eb5-4e95-a44b-6d507f4f539d
        def visit_Name(self, node: ast.Name) -> ast.Name:
            if isinstance(node.ctx, ast.Store):
                new_name = f"v{self._var_counter}"
                self._var_map[node.id] = new_name
                self._var_counter += 1
                node.id = new_name
            elif node.id in self._var_map:
                node.id = self._var_map[node.id]
            self.generic_visit(node)
            return node

        # ID: 86ecbe35-65c3-4338-bfbd-1c55c3ca53fb
        def visit_Constant(self, node: ast.Constant) -> ast.Constant:
            # erase string literals (docstrings)
            if isinstance(node.value, str):
                node.value = ""
            return node

    normalized = Normalizer().visit(copy.deepcopy(node))
    return ast.dump(normalized, indent=0)


# ID: 6b0d7c1e-52a4-4f0b-9b0e-3a8c6d1f7e25
def find_untagged_public_symbols(source: str) -> list[tuple[str, int]]:
    """``(qualified name, definition line)`` of public symbols without an ID.

    In file order; lines are 1-based. Unparseable source yields an empty list.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    lines = source.split("\n")
    found: list[tuple[str, int]] = []

    def _visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            name = prefix
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = f"{prefix}{child.name}."
                result = find_symbol_id_and_def_line(child, lines)
                if not child.name.startswith("_") and not result.has_id:
                    found.append((name[:-1], result.definition_line_num))
            _visit(child, name)

    _visit(tree, "")
    return sorted(found, key=lambda item: item[1])


# ID: 0f4b9a63-8e17-4d2c-a5c9-71d2e6b3f840
def insert_id_tag(lines: list[str], definition_line: int) -> None:
    """Insert a fresh ``# ID:`` line above the 1-based ``definition_line``.

    ``lines`` is the source split on ``"\\n"``. The new line copies the
    definition's indentation and line ending; no other line changes.
    """
    line = lines[definition_line - 1]
    indent = line[: len(line) - len(line.lstrip())]
    ending = "\r" if line.endswith("\r") else ""
    lines.insert(definition_line - 1, f"{indent}# ID: {uuid.uuid4()}{ending}")
