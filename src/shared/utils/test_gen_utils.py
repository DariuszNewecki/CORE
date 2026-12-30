# src/shared/utils/test_gen_utils.py
"""
Pure AST utilities for test generation.

Extracted from body/atomic/build_test_for_symbol_action.py (ADR-140 D7).
Shared so both the Will-tier cognitive delegate and any future callers can
use them without importing Body infrastructure.

All functions are pure: no I/O, no side effects, no external dependencies
beyond the standard library.
"""

from __future__ import annotations

import ast
import builtins
import re
from pathlib import Path


_BUILTIN_NAMES = frozenset(dir(builtins)) | {"self", "cls"}


# ID: 920fb04b-fc53-42f0-8e62-23bde354db01
def find_symbol_node(
    tree: ast.Module, symbol_name: str
) -> ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | None:
    """Locate the AST node for a symbol name: a plain top-level function/class,
    or a dotted ``ClassName.method_name`` reference to a method nested inside
    a class. Shared lookup behind ``extract_symbol_code`` and
    ``extract_referenced_module_constants`` — both need the same node."""
    class_name, _dot, method_name = symbol_name.partition(".")
    if method_name:
        for node in ast.iter_child_nodes(tree):
            if isinstance(node, ast.ClassDef) and node.name == class_name:
                for child in ast.iter_child_nodes(node):
                    if (
                        isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                        and child.name == method_name
                    ):
                        return child
                return None
        return None

    for node in ast.iter_child_nodes(tree):
        if (
            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and node.name == symbol_name
        ):
            return node
    return None


# ID: e849337b-b8f4-4d34-8681-a5b42e6aae73
def extract_symbol_code(source_path: Path, symbol_name: str) -> str | None:
    """Extract the source text of a named symbol via AST.

    ``symbol_name`` is either a plain top-level function/class name, or a
    dotted ``ClassName.method_name`` reference to a method nested inside a
    class (test-gen's ``symbol_kind == "method"`` case). A bare top-level
    scan with ``ast.iter_child_nodes(tree)`` never matches a dotted name —
    no top-level node's ``.name`` is ever ``"ClassName.method_name"`` — so
    that case silently returned None, and callers fell back to a bare
    signature comment with no real implementation for the LLM to ground a
    test in (confirmed cause of outright-hallucinated mocks for method-kind
    symbols; ~40% of failed will/workers test-gen attempts are method-kind).
    """
    try:
        source = source_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(source_path))
    except (OSError, SyntaxError):
        return None

    node = find_symbol_node(tree, symbol_name)
    return ast.get_source_segment(source, node) if node else None


# ID: ccb7ff4a-4932-41a5-b780-8c7116bfb8a8
def extract_action_id(source_path: Path, symbol_name: str) -> str | None:
    """The id of the protected action that *symbol_name* is (``@atomic_action``),
    as written there (a string, or the name of a constant), or None when it is
    not one."""
    try:
        tree = ast.parse(source_path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return None
    node = find_symbol_node(tree, symbol_name)
    for decorator in node.decorator_list if node else []:
        if (
            isinstance(decorator, ast.Call)
            and isinstance(decorator.func, ast.Name)
            and decorator.func.id == "atomic_action"
        ):
            for keyword in decorator.keywords:
                if keyword.arg == "action_id":
                    return ast.unparse(keyword.value)
    return None


# ID: a06176f3-724b-41d2-9de5-2cd7429f9c4a
def extract_constructor_signature(source_path: Path, class_name: str) -> str | None:
    """Extract a class's ``__init__`` source, for method-level test-gen callers.

    Method-level extraction (``extract_symbol_code`` with a dotted
    ``ClassName.method_name``) returns only the method's own body — the
    containing class's constructor is never included, so an LLM generating
    a test for that method has no way to know whether the class needs
    constructor arguments. Confirmed live: db_sync_worker.py's DbSyncWorker
    requires ``core_context`` in ``__init__`` (not the common no-arg worker
    pattern), and two independent generation attempts both produced
    ``DbSyncWorker()`` with no arguments — a guess from the prompt's general
    guidance, not grounded in code the LLM never saw.

    Returns None if the class or an explicit ``__init__`` isn't found — a
    subclass with no constructor of its own relies on its base class's
    default, which has nothing local to extract; that's useful information
    (absence), not an extraction failure.
    """
    try:
        source = source_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(source_path))
    except (OSError, SyntaxError):
        return None

    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            for child in ast.iter_child_nodes(node):
                if (
                    isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and child.name == "__init__"
                ):
                    return ast.get_source_segment(source, child)
            return None
    return None


def _locally_bound_names(node: ast.AST) -> set[str]:
    """Names bound *within* a symbol's own AST — parameters, assignment
    targets, import aliases, exception names, nested def/class names. These
    are never candidates for module-level constant lookup; a name shadowed
    locally isn't the module-level thing of the same name."""
    bound: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store):
            bound.add(child.id)
        elif isinstance(child, ast.arg):
            bound.add(child.arg)
        elif isinstance(child, ast.alias):
            bound.add(child.asname or child.name.split(".")[0])
        elif isinstance(child, ast.ExceptHandler) and child.name:
            bound.add(child.name)
        elif (
            isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and child is not node
        ):
            bound.add(child.name)
    return bound


def _referenced_names(node: ast.AST) -> set[str]:
    """Names read (not assigned) anywhere within a symbol's own AST."""
    return {
        child.id
        for child in ast.walk(node)
        if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Load)
    }


# ID: bb256f87-d81d-4094-b144-cc9bceb0c950
def extract_referenced_module_constants(
    source_path: Path, symbol_name: str
) -> str | None:
    """Extract module-level constant assignments a symbol reads but doesn't define.

    Neither ``extract_symbol_code`` nor ``extract_constructor_signature``
    includes module-level names the symbol's own body references (e.g. a
    worker's ``run()`` reading a module-level ``_ARTIFACT_TYPE = "python"``
    or ``_CFG = load_operational_config()...``) — only the symbol's own
    source. An LLM generating a test against that incomplete context has to
    guess these values, and confirmed live (prompt_extractor_worker), it
    guesses plausible-sounding wrong ones (``"ai.prompt"`` instead of the
    real ``"python"``), producing assertion failures the generation loop
    can't self-diagnose (the real value only exists as a runtime diff, and
    the current flow doesn't feed sandbox-validate failures back into a
    repair attempt — see ADR-135 D3 vs. the flow.build_test_for_symbol.yaml
    step ordering).

    Finds identifiers the symbol reads (``ast.Load``) that aren't bound
    locally within it (parameters, local assignments, imports, nested
    defs) or a builtin, then returns the source of any module-level
    top-level assignment (``NAME = ...`` or annotated) matching one of
    those names, in source order. Returns None if the symbol isn't found
    or references no module-level constants.
    """
    try:
        source = source_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(source_path))
    except (OSError, SyntaxError):
        return None

    node = find_symbol_node(tree, symbol_name)
    if node is None:
        return None

    referenced = _referenced_names(node) - _locally_bound_names(node) - _BUILTIN_NAMES
    if not referenced:
        return None

    matches: list[str] = []
    for top_level in ast.iter_child_nodes(tree):
        name: str | None = None
        if (
            isinstance(top_level, ast.Assign)
            and len(top_level.targets) == 1
            and isinstance(top_level.targets[0], ast.Name)
        ):
            name = top_level.targets[0].id
        elif (
            isinstance(top_level, ast.AnnAssign)
            and isinstance(top_level.target, ast.Name)
            and top_level.value is not None
        ):
            name = top_level.target.id

        if name and name in referenced:
            segment = ast.get_source_segment(source, top_level)
            if segment:
                matches.append(segment)

    return "\n".join(matches) if matches else None


# ID: 2945734a-9bbb-4ea2-9d28-f3999f938112
def derive_module_path(source_file: str) -> str:
    """Convert repo-relative source path to importable module path.

    "src/will/workers/foo.py" -> "will.workers.foo"
    """
    return source_file.removeprefix("src/").removesuffix(".py").replace("/", ".")


# ID: 30d6be8a-405c-4029-81d0-f330a700d5af
def extract_from_fences(raw: str) -> str | None:
    """Extract code content from ```python ... ``` or ``` ... ``` fences.

    The block ends at a line that is only a fence (Markdown's closing
    fence), not at the first ``` anywhere: a generated test for code that
    handles fenced LLM output contains ``` inside its string literals, and
    cutting there left an unterminated string (four modules' tests failed
    this way four times each, then were delegated, 2026-11). When several
    fence-only lines follow, the first that closes parseable Python wins; if
    none does, the first. A reply whose closing ``` sits at the end of a code
    line still ends there.
    """
    for fence_start in ("```python", "```"):
        start = raw.find(fence_start)
        if start == -1:
            continue
        newline = raw.find("\n", start)
        if newline == -1:
            continue
        body = raw[newline + 1 :]
        closes = [m.start() for m in _CLOSING_FENCE.finditer(body)]
        for end in closes:
            code = body[:end].strip()
            if _parses(code):
                return code
        if closes:
            return body[: closes[0]].strip()
        end = body.find("```")
        if end == -1:
            continue
        return body[:end].strip()
    return None


_CLOSING_FENCE = re.compile(r"^[ \t]*```[ \t]*$", flags=re.MULTILINE)


def _parses(code: str) -> bool:
    try:
        ast.parse(code)
    except (SyntaxError, ValueError):
        return False
    return True


# ID: 699bd651-48b7-4399-85a7-4c759d37efa1
def strip_leading_future_imports(code: str) -> str:
    """Remove leading ``from __future__ import ...`` lines from a snippet.

    ``from __future__`` imports are only legal at the very top of a module,
    before any other statement. The context_aware_test_gen prompt mandates
    every generated snippet begin with ``from __future__ import annotations``.
    When ``build.test_for_symbol`` *appends* such a snippet to an existing
    test file, that mandated import lands mid-file and raises
    ``SyntaxError: from __future__ imports must occur at the beginning of the
    file`` at pytest collection (#792) — masking the real signal and rolling
    the finding toward circuit-breaker abandonment.

    The caller owns re-adding exactly one future import at the file top for a
    fresh file; this strips the snippet's own copy so it never lands mid-file.
    Only the leading header region is scanned — blank lines and comments are
    preserved, and a ``from __future__`` occurring after real code (which
    would already be a caller bug, not ours to rewrite) is left untouched.
    """
    lines = code.splitlines()
    result: list[str] = []
    past_header = False
    for line in lines:
        stripped = line.strip()
        if not past_header and stripped.startswith("from __future__ import"):
            continue
        if stripped and not stripped.startswith("#"):
            past_header = True
        result.append(line)
    return "\n".join(result).lstrip("\n")
