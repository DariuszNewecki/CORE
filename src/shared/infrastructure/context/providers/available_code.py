# src/shared/infrastructure/context/providers/available_code.py
"""
What a file can use from CORE's own source, as text for a prompt (#1690, #1698).

The repair AI guessed names that do not exist because it never saw what the
imported classes offer. This reads that from the source with ``ast``: nothing is
imported or run, and no database or vector store is asked.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


# 90% of the files need less than 4,000 characters for their direct imports.
MAX_CHARS = 12_000
# A class the task names is shown with its own source up to this length.
MAX_CLASS_SOURCE_CHARS = 4_000

_OWN_PACKAGES = ("api", "body", "cli", "mind", "shared", "will")
_MAX_REEXPORTS = 5

_Function = ast.FunctionDef | ast.AsyncFunctionDef
_Definition = ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef


@dataclass(frozen=True)
class _Found:
    """A class or function and the module it is defined in."""

    module: str
    node: _Definition
    # Set when the import names a module-level object of the class *node*.
    instance: str | None = None


# ID: 8b3f2c1d-6f0e-4f58-9d43-0a4c7be1d3a2
def describe_available_code(src_root: Path, source: str, text: str = "") -> str:
    """The classes and functions *source* imports from CORE, with the public
    methods, their signatures and the typed fields; then the types of the fields
    that *source* uses on them. Empty when it imports nothing of CORE's.

    *text* is what is asked for in words: the CORE classes it names come first,
    with the types of all their fields, for *source* may not use them yet. These
    are shown as they are written: an outline does not say what a field such as
    ``dict[str, Any]`` holds, their code does (#1749).

    Raises SyntaxError when *source* is not Python."""
    tree = ast.parse(source)
    named = _unique(_named_classes(src_root, text))
    imported = _unique(
        found
        for module, name in [*_own_imports(tree), *_untyped_context(tree)]
        if (found := _resolve(src_root, module, name)) is not None
    )
    used = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    asked_for = _unique(
        found
        for group in (named, _types_of_fields(src_root, named, None))
        for found in group
    )
    # In the order of need, for what does not fit is left out from the end.
    wanted = _unique(
        found
        for group in (
            asked_for,
            imported,
            _types_of_fields(src_root, imported, used),
        )
        for found in group
    )
    shown = {(f.module, f.node.name): f for f in reversed(wanted)}
    blocks = [
        (f in asked_for and _as_written(src_root, f)) or _describe(src_root, f)
        for f in wanted
        if f.instance or shown[f.module, f.node.name] is f
    ]
    return _within_cap(blocks)


def _within_cap(blocks: list[str]) -> str:
    """Whole blocks up to MAX_CHARS; what does not fit is named."""
    kept: list[str] = []
    left_out: list[str] = []
    size = 0
    for block in blocks:
        if size + len(block) > MAX_CHARS:
            left_out.append(block.splitlines()[0].removeprefix("# "))
            continue
        kept.append(block)
        size += len(block)
    if left_out:
        kept.append("# Left out for length, so not shown here: " + "; ".join(left_out))
    return "\n\n".join(kept)


def _unique(found: Iterator[_Found]) -> list[_Found]:
    return list({(f.module, f.node.name, f.instance): f for f in found}.values())


def _own_imports(tree: ast.AST) -> Iterator[tuple[str, str]]:
    """(module, name) of every ``from <CORE module> import <name>``, those under
    TYPE_CHECKING and inside functions included."""
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and not node.level:
            if node.module.split(".")[0] in _OWN_PACKAGES:
                yield from ((node.module, alias.name) for alias in node.names)


def _named_classes(src_root: Path, text: str) -> Iterator[_Found]:
    """Every class of CORE whose name is a word of *text*. A name that several
    modules use gives all of them; the title says which is which."""
    words = set(re.findall(r"\b[A-Z]\w*[a-z]\w*[A-Z]\w*\b", text))
    if not words:
        return
    defined = re.compile(rf"^class ({'|'.join(sorted(words))})\b", re.MULTILINE)
    for path in sorted(src_root.rglob("*.py")):
        if defined.search(path.read_text(encoding="utf-8")) is None:
            continue
        parts = path.relative_to(src_root).with_suffix("").parts
        module = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
        for node in _parse(path, path.stat().st_mtime_ns).body:
            if isinstance(node, ast.ClassDef) and node.name in words:
                yield _Found(module, node)


def _untyped_context(tree: ast.AST) -> Iterator[tuple[str, str]]:
    """CoreContext, for a file that takes a ``core_context`` without its type.
    Every ``core_context`` parameter that has a type in CORE has this one."""
    for node in ast.walk(tree):
        if isinstance(node, ast.arg) and node.arg == "core_context":
            hint = ast.unparse(node.annotation) if node.annotation else "Any"
            if hint == "Any":
                yield "shared.context", "CoreContext"
                return


@lru_cache(maxsize=512)
def _parse(path: Path, _mtime_ns: int) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _module(src_root: Path, module: str) -> ast.Module | None:
    base = src_root.joinpath(*module.split("."))
    for path in (base.with_suffix(".py"), base / "__init__.py"):
        if path.is_file():
            return _parse(path, path.stat().st_mtime_ns)
    return None


def _resolve(
    src_root: Path, module: str, name: str, hops: int = _MAX_REEXPORTS
) -> _Found | None:
    """Where *name* of *module* is defined, through re-exports; for an object
    made at module level (``x = SomeClass(...)``), its class."""
    tree = _module(src_root, module)
    if tree is None:
        return None
    for node in tree.body:
        if isinstance(node, _Definition) and node.name == name:
            return _Found(module, node)
    if hops == 0:
        return None
    made_by = _made_by(tree, name)
    if made_by is not None and made_by != name:
        found = _resolve(src_root, module, made_by, hops - 1)
        if found is not None and isinstance(found.node, ast.ClassDef):
            return _Found(found.module, found.node, instance=name)
        return None
    for imported in ast.walk(tree):
        if not isinstance(imported, ast.ImportFrom):
            continue
        for alias in imported.names:
            if (alias.asname or alias.name) == name:
                origin = _absolute(src_root, module, imported)
                return _resolve(src_root, origin, alias.name, hops - 1)
    return None


def _absolute(src_root: Path, module: str, node: ast.ImportFrom) -> str:
    if not node.level:
        return node.module or ""
    parts = module.split(".")
    is_package = src_root.joinpath(*parts, "__init__.py").is_file()
    parts = parts[: len(parts) - node.level + (1 if is_package else 0)]
    return ".".join([*parts, *([node.module] if node.module else [])])


def _made_by(tree: ast.Module, name: str) -> str | None:
    """``SomeClass`` when the module says ``name = SomeClass(...)``."""
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        else:
            continue
        if any(isinstance(t, ast.Name) and t.id == name for t in targets):
            if isinstance(value, ast.Call) and isinstance(value.func, ast.Name):
                return value.func.id
    return None


def _bases(src_root: Path, found: _Found) -> list[_Found]:
    """The class and its CORE base classes, nearest first."""
    line, queue = [found], [found]
    while queue:
        owner = queue.pop(0)
        if not isinstance(owner.node, ast.ClassDef):
            continue
        for base in owner.node.bases:
            if isinstance(base, ast.Name):
                parent = _resolve(src_root, owner.module, base.id)
                if parent is not None and all(parent.node is not f.node for f in line):
                    line.append(parent)
                    queue.append(parent)
    return line


def _typed_fields(node: ast.ClassDef) -> list[ast.AnnAssign]:
    return [
        stmt
        for stmt in node.body
        if isinstance(stmt, ast.AnnAssign)
        and isinstance(stmt.target, ast.Name)
        and not stmt.target.id.startswith("_")
    ]


def _types_of_fields(
    src_root: Path, owners: list[_Found], used: set[str] | None
) -> Iterator[_Found]:
    """The classes in the types of the fields named in *used*; None: of all."""
    for part in (part for owner in owners for part in _bases(src_root, owner)):
        if not isinstance(part.node, ast.ClassDef):
            continue
        for field in _typed_fields(part.node):
            if not isinstance(field.target, ast.Name):
                continue
            if used is not None and field.target.id not in used:
                continue
            for name in ast.walk(field.annotation):
                if isinstance(name, ast.Name):
                    found = _resolve(src_root, part.module, name.id)
                    if found is not None and isinstance(found.node, ast.ClassDef):
                        yield found


def _as_written(src_root: Path, found: _Found) -> str | None:
    """The source of the class; None when it is too long to show whole."""
    base = src_root.joinpath(*found.module.split("."))
    path = next(
        p for p in (base.with_suffix(".py"), base / "__init__.py") if p.exists()
    )
    node = found.node
    first = min([node.lineno, *(d.lineno for d in node.decorator_list)])
    lines = path.read_text(encoding="utf-8").splitlines()[first - 1 : node.end_lineno]
    text = "\n".join([f"# {found.module}.{node.name}, as written", *lines])
    return text if len(text) <= MAX_CLASS_SOURCE_CHARS else None


def _describe(src_root: Path, found: _Found) -> str:
    node = found.node
    if isinstance(node, _Function):
        lines = [f"# {found.module}.{node.name}", *_signature(node)]
        return "\n".join(lines)
    title = f"# {found.module}.{node.name}"
    if found.instance:
        title += f"; `{found.instance}` is one object of this class"
    lines = [title, f"class {node.name}:"]
    lines += [f"    {line}" for line in _first_doc_line(node)]
    seen: set[str] = set()
    for part in _bases(src_root, found):
        if not isinstance(part.node, ast.ClassDef):
            continue
        body: list[str] = []
        for field in _typed_fields(part.node):
            if isinstance(field.target, ast.Name) and field.target.id not in seen:
                seen.add(field.target.id)
                body.append(f"    {field.target.id}: {ast.unparse(field.annotation)}")
        for method in part.node.body:
            if not isinstance(method, _Function) or method.name in seen:
                continue
            if method.name.startswith("_") and method.name != "__init__":
                continue
            seen.add(method.name)
            body += [f"    {line}" for line in _signature(method)]
        if body and part is not found and part.node is not node:
            lines.append(f"    # inherited from {part.module}.{part.node.name}")
        lines += body
    return "\n".join(lines)


def _signature(node: _Function) -> list[str]:
    kept = [
        f"@{ast.unparse(d)}"
        for d in node.decorator_list
        if isinstance(d, ast.Name)
        and d.id in ("property", "classmethod", "staticmethod")
    ]
    prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    returns = f" -> {ast.unparse(node.returns)}" if node.returns else ""
    head = f"{prefix} {node.name}({ast.unparse(node.args)}){returns}: ..."
    return [*kept, head, *(f"    {line}" for line in _first_doc_line(node))]


def _first_doc_line(node: _Definition) -> list[str]:
    doc = (ast.get_docstring(node) or "").strip().splitlines()
    return [f"# {doc[0].strip()}"] if doc else []
