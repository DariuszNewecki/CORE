# src/shared/utils/import_graph.py
"""Which file under src/ uses which, read from the code itself.

One graph for two readers: the rule ``purity.no_orphan_files`` (what does
nothing reach?) and the facts CORE looks up about an order (who uses this
file?). A use is an import, or a string that names a module: a dotted
``module.Class`` path or a ``"src/....py"`` path. Comments and docstrings are
not uses.

Reads files; writes nothing and knows no layer.
"""

from __future__ import annotations

import ast
import fnmatch
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from shared.logger import getLogger


logger = getLogger(__name__)

_DOTTED_NAME = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+")


@dataclass
# ID: 61fff1d8-fad9-4565-8954-e9644e590c07
class FileUses:
    """The src/ files one file uses, by how it names them."""

    imported: list[Path] = field(default_factory=list)
    named: list[Path] = field(default_factory=list)
    """Loaded by a string: a dotted module name or a path."""
    beside: list[Path] = field(default_factory=list)
    """``import x`` where only a file beside this one is called x. Python finds
    that file only when this one is started as a script."""
    error: str | None = None
    """Why the file could not be read; the lists are empty then."""

    # ID: 441cde33-c437-45dd-ba0c-b2d413dbf548
    def all(self) -> list[Path]:
        """Every used file, however it is named."""
        return [*self.imported, *self.named, *self.beside]


@dataclass
# ID: 5bcce578-6ca2-4edb-bbd4-e1709517e32e
class DeclaredModules:
    """The files the law loads: a worker's module, a phase's implementation."""

    files: dict[Path, str] = field(default_factory=dict)
    """File -> what it is declared as, e.g. ``worker workers/x``."""
    problems: list[str] = field(default_factory=list)


# ID: 7d586ecd-d1be-4f3b-9a5e-fb139d9e14f3
class ImportGraph:
    """The uses between the Python files of one repository's src/."""

    def __init__(self, repo_path: Path) -> None:
        self.repo_path = repo_path
        self.src_root = repo_path / "src"
        self._uses: dict[Path, FileUses] = {}

    # ID: 4b66c924-6f0e-43e7-b031-52cf6e2b5780
    def uses(self, file_path: Path) -> FileUses:
        """What *file_path* uses. Each file is read once."""
        if file_path not in self._uses:
            self._uses[file_path] = self._read(file_path)
        return self._uses[file_path]

    # ID: 8692191e-8d96-4130-94b7-be12aa02cddc
    def reachable(self, seeds: Iterable[Path]) -> set[Path]:
        """Every file that is used, directly or not, from *seeds*."""
        reached: set[Path] = set()
        queue = list(seeds)
        while queue:
            current = queue.pop()
            if current in reached:
                continue
            reached.add(current)
            queue.extend(f for f in self.uses(current).all() if f not in reached)
        return reached

    # ID: 18a04f76-ed0d-4d50-bc52-b70215f53202
    def entry_files(self, entry_points: Iterable[str]) -> set[Path]:
        """The files behind the declared entry points (files or folders)."""
        files: set[Path] = set()
        for entry in entry_points:
            path = self.repo_path / entry
            if path.is_dir():
                files.update(path.rglob("*.py"))
            elif path.is_file():
                files.add(path)
        return files

    # ID: 71e72551-dbb4-445d-ad8d-63f2dbdcd5b7
    def declared_modules(self, intent_repo: Any) -> DeclaredModules:
        """The files of the declared workers and phases, through *intent_repo*."""
        declared = DeclaredModules()
        try:
            for worker_id in intent_repo.list_workers():
                try:
                    worker = intent_repo.load_worker(worker_id)
                    module = worker.get("implementation", {}).get("module")
                    if module:
                        found = self._module_file(module, self.src_root)
                        if found is not None:
                            declared.files[found] = f"worker {worker_id}"
                except Exception as exc:
                    logger.warning("could not load worker %s: %s", worker_id, exc)
                    declared.problems.append(f"{worker_id}: {exc}")
        except Exception as exc:
            logger.warning("declared workers could not be read: %s", exc)
            declared.problems.append(f"workers: {exc}")
        # phase_registry loads each `implementation: module.Class` by name.
        try:
            for phase_id in intent_repo.list_phases():
                named = intent_repo.load_phase(phase_id).get("implementation")
                if isinstance(named, str):
                    found = self.named_file(named)
                    if found is not None:
                        declared.files.setdefault(found, f"phase {phase_id}")
        except Exception as exc:
            logger.warning("declared phases could not be read: %s", exc)
            declared.problems.append(f"phases: {exc}")
        return declared

    # ID: 417e2b5e-bfd0-4f27-b4ea-5eb72e027b72
    def named_file(self, value: str) -> Path | None:
        """The src/ file a string names, if any.

        Accepts a ``"src/....py"`` path, a dotted module path, or a dotted
        ``module.Class`` path (resolved by dropping the last segment). Anything
        else, including dotted strings that resolve to nothing, returns None.
        """
        if value.startswith("src/") and value.endswith(".py"):
            candidate = self.repo_path / value
            return candidate if candidate.is_file() else None
        if not _DOTTED_NAME.fullmatch(value):
            return None
        parts = value.split(".")
        for end in (len(parts), len(parts) - 1):
            if end < 1:
                continue
            for candidate in _module_paths(self.src_root, parts[:end]):
                if candidate.is_file():
                    return candidate
        return None

    def _module_file(self, module: str, base: Path) -> Path | None:
        """The file of dotted *module* below *base*: a module or a package."""
        for candidate in _module_paths(base, module.split(".")):
            if candidate.exists():
                return candidate
        return None

    def _add_import(self, module: str, file_path: Path, uses: FileUses) -> None:
        found = self._module_file(module, self.src_root)
        if found is not None:
            uses.imported.append(found)
            return
        beside = file_path.parent.joinpath(*module.split(".")).with_suffix(".py")
        if beside.exists():
            uses.beside.append(beside)

    def _read(self, file_path: Path) -> FileUses:
        uses = FileUses()
        try:
            tree = ast.parse(
                file_path.read_text(encoding="utf-8"), filename=str(file_path)
            )
        except (SyntaxError, OSError) as exc:
            uses.error = f"{type(exc).__name__}: {exc}"
            return uses
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self._add_import(alias.name, file_path, uses)
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    uses.imported.extend(_relative_imports(node, file_path))
                elif node.module:
                    self._add_import(node.module, file_path, uses)
                    # `from X import Y` may bind submodule Y of package X.
                    # Other names (classes, functions) resolve to nothing.
                    for alias in node.names:
                        if alias.name != "*":
                            self._add_import(
                                f"{node.module}.{alias.name}", file_path, uses
                            )
        # Bare string statements (docstrings) are prose, not a use.
        prose = {
            id(n.value)
            for n in ast.walk(tree)
            if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)
        }
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and id(node) not in prose
            ):
                target = self.named_file(node.value)
                if target is not None:
                    uses.named.append(target)
        return uses


# ID: 45aa6ca5-ffbb-4321-9038-123555aeb0d9
def is_excluded(rel_path: str, patterns: Iterable[str]) -> bool:
    """True when the unused-file check leaves *rel_path* out."""
    return any(fnmatch.fnmatch(rel_path, pattern) for pattern in patterns)


def _module_paths(base: Path, parts: list[str]) -> tuple[Path, Path]:
    return (
        base.joinpath(*parts).with_suffix(".py"),
        base.joinpath(*parts, "__init__.py"),
    )


def _relative_imports(node: ast.ImportFrom, file_path: Path) -> list[Path]:
    """The files of `from .x import y` / `from ..x import y`. The dots count
    the folders up from the importing file, so src/ is no help here."""
    base = file_path.parent
    for _ in range(node.level - 1):
        base = base.parent
    found: list[Path] = []
    if node.module:
        parts = node.module.split(".")
        found += [p for p in _module_paths(base, parts) if p.exists()]
        base = base.joinpath(*parts)
    for alias in node.names:
        if alias.name != "*":
            found += [p for p in _module_paths(base, [alias.name]) if p.exists()]
    return found
