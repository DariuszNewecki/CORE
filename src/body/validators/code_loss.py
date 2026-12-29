# src/body/validators/code_loss.py

"""What an AI repair removed from the file it was asked to repair (#1684).

An AI that may try again can also "pass" by deleting the code a rule complains
about. The repair is compared with the original file, never with the previous
attempt, so that a little lost per attempt adds up.

This finds and describes the loss; it does not judge what the code does. How
much may go is law: ``repair_loss`` in operational_config.yaml.
"""

from __future__ import annotations

import ast
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING

from body.atomic.modularity_fix import _check_decorator_conservation


if TYPE_CHECKING:
    from shared.infrastructure.intent.operational_config import RepairLossConfig

_Function = ast.FunctionDef | ast.AsyncFunctionDef


@dataclass(frozen=True)
# ID: 68d5d7b9-5751-4dd7-bef9-5286c42d201e
class LossLimits:
    """A repair is refused when it removes more than both."""

    share: float
    statements: int


# ID: 87faa630-ae8c-42f9-b85a-34122b0e0373
def loss_limits(config: RepairLossConfig) -> LossLimits | None:
    """The limits the law gives, or None when it gives none that can be used."""
    share, statements = config.max_share_removed, config.max_statements_removed
    if share is None or statements is None:
        return None
    if not 0 <= share < 1 or statements < 0:
        return None
    return LossLimits(share=share, statements=statements)


# ID: 55327111-38e9-4aba-b5b6-56a1de6d8904
def find_lost_code(
    original: str, repaired: str, limits: LossLimits | None
) -> list[str]:
    """What *repaired* lost against *original*, one sentence per loss; empty when
    nothing was lost. Both texts must be valid Python. ``limits=None`` leaves out
    the statement count: only for a refactoring, which may do the same with less."""
    before, after = ast.parse(original), ast.parse(repaired)
    losses = _removed(before, after)
    losses += [
        f"registration decorator removed: {missing}"
        # A neutral path: the check skips files named __init__.py.
        for missing in _check_decorator_conservation(
            original, [{"path": "repaired.py", "content": repaired}]
        )
    ]
    losses += [f"function emptied: {name}" for name in _emptied(before, after)]

    if limits is None:
        return losses
    had = _count_statements(before)
    removed = had - _count_statements(after)
    if removed > limits.statements and removed > had * limits.share:
        losses.append(
            f"{removed} of {had} statements removed ({removed / had:.0%}); at most "
            f"{limits.share:.0%} or {limits.statements} statements may go"
        )
    return losses


# ID: 96d1ccea-e590-4c20-bde5-9c693b2ba13b
def find_refactoring_losses(original: str, files: dict[str, str]) -> list[str]:
    """Why the refactored *files* cannot replace *original* (#1696): a file that
    is not valid Python, or lost code. The files are judged together, so code
    that moved to another file is not lost."""
    problems = []
    for path, code in files.items():
        try:
            ast.parse(code)
        except (SyntaxError, ValueError) as exc:
            problems.append(f"{path} is not valid Python: {exc}")
    return problems or find_lost_code(original, "\n".join(files.values()), None)


def _removed(before: ast.Module, after: ast.Module) -> list[str]:
    """Every class, function and class attribute that is gone, private ones and
    ``__init__`` included, by qualified name (#1691). Counted per name, so that a
    setter is missed beside its property."""
    had, has = _definitions(before), _definitions(after)
    left = Counter(name for _, name in has.elements())
    return [
        f"{kind} removed: {name}"
        for (kind, name), count in sorted(had.items(), key=lambda item: item[0][1])
        # An attribute that became a property, or the reverse, is still there.
        if left[name] < (1 if kind == "class attribute" else count)
    ]


def _definitions(tree: ast.Module) -> Counter[tuple[str, str]]:
    """(kind, qualified name) of what *tree* defines."""
    found: Counter[tuple[str, str]] = Counter()

    def _collect(node: ast.AST, prefix: str, in_class: bool) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                is_class = isinstance(child, ast.ClassDef)
                found["class" if is_class else "function", prefix + child.name] += 1
                _collect(child, f"{prefix}{child.name}.", is_class)
                continue
            if in_class and isinstance(child, (ast.Assign, ast.AnnAssign)):
                targets = (
                    child.targets if isinstance(child, ast.Assign) else [child.target]
                )
                for target in targets:
                    for name in ast.walk(target):
                        if isinstance(name, ast.Name):
                            found["class attribute", prefix + name.id] += 1
            _collect(child, prefix, in_class)

    _collect(tree, "", False)
    return found


def _emptied(before: ast.Module, after: ast.Module) -> list[str]:
    """Functions that did something and now do nothing. Counted per name: a
    property and its setter, or an overload and its implementation, share one."""
    working_before, _ = _functions_by_name(before)
    working_after, empty_after = _functions_by_name(after)
    _, empty_before = _functions_by_name(before)
    return sorted(
        name
        for name, count in working_before.items()
        if working_after[name] < count and empty_after[name] > empty_before[name]
    )


def _functions_by_name(tree: ast.Module) -> tuple[Counter[str], Counter[str]]:
    """How many working and how many empty functions each qualified name has."""
    working: Counter[str] = Counter()
    empty: Counter[str] = Counter()

    def _collect(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, _Function):
                (empty if _does_nothing(child) else working)[prefix + child.name] += 1
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                _collect(child, f"{prefix}{child.name}.")
            else:
                _collect(child, prefix)

    _collect(tree, "")
    return working, empty


def _does_nothing(function: _Function) -> bool:
    return all(_is_filler(stmt) or _is_stub(stmt) for stmt in function.body)


def _is_filler(stmt: ast.stmt) -> bool:
    """``pass``, ``...``, a docstring or another bare constant."""
    return isinstance(stmt, ast.Pass) or (
        isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)
    )


def _is_stub(stmt: ast.stmt) -> bool:
    """``raise NotImplementedError`` or a return of nothing."""
    if isinstance(stmt, ast.Return):
        return stmt.value is None or (
            isinstance(stmt.value, ast.Constant) and stmt.value.value is None
        )
    if isinstance(stmt, ast.Raise):
        raised = stmt.exc.func if isinstance(stmt.exc, ast.Call) else stmt.exc
        return isinstance(raised, ast.Name) and raised.id == "NotImplementedError"
    return False


def _count_statements(tree: ast.Module) -> int:
    """Imports and filler do not count, so neither can hide a loss."""
    return sum(
        1
        for node in ast.walk(tree)
        if isinstance(node, ast.stmt)
        and not isinstance(node, (ast.Import, ast.ImportFrom))
        and not _is_filler(node)
    )
