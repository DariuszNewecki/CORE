# src/body/services/order_facts.py
"""What CORE looks up about an order before it is planned, without AI.

Which existing files an order names, who uses them, and which commands already
exist in a command group it names. Every line is a look-up in the code and the
law; a look-up that failed says ``could not check``, never "used" or "not used".
The import graph, entry points and exclusions are those of the rule
``purity.no_orphan_files``.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from shared.infrastructure.git_service import GitService
from shared.infrastructure.intent.intent_repository import IntentRepository
from shared.infrastructure.intent.law_roots import (
    intent_root_for,
    law_path,
    law_relpath,
    specs_root_for,
)
from shared.logger import getLogger
from shared.utils.import_graph import ImportGraph, is_excluded


logger = getLogger(__name__)

NO_FILE = "the order names no existing file"
_UNUSED_RULE = "purity.no_orphan_files"
_COMMANDS_ROOT = "src/cli/resources"
_TEXT_FILES = (".py", ".yaml", ".yml", ".json", ".md")
_MOST_HITS = 8  # a name that fits more files than this names none of them

_QUOTED = re.compile(r"`([^`\n]+)`")
_PATH = re.compile(r"[\w./-]*\w\.(?:py|ya?ml|json|md)\b")
_DOTTED = re.compile(r"\b[a-z_]\w*(?:\.\w+)+")
_WORD = re.compile(r"[A-Za-z_]\w*")
# A plain word is a name when the order says so: "class X", "X class", "x()".
_CALLED_ONE = (
    re.compile(r"\b(?:class|function|method)\s+`?([A-Za-z_]\w*)"),
    re.compile(r"\b([A-Za-z_]\w*)`?\s+(?:class|function|method)\b"),
    re.compile(r"\b([A-Za-z_]\w*)\(\)"),
)


# ID: 60e24824-3331-48c7-94c3-44618311f19f
class RepoTexts:
    """The text files of one repository and of the law that governs it, by
    their repository name. The law may lie beside the code (`law_roots`)."""

    def __init__(self, repo_path: Path) -> None:
        self.repo_path = repo_path
        self.problems: list[str] = []
        """Sources that could not be read, each with the reason."""
        self._texts: dict[str, str | None] = {}
        names: set[str] = set()
        try:
            names.update(
                name
                for name in GitService(repo_path).list_tracked_files()
                if not name.startswith((".intent/", ".specs/"))
            )
        except Exception as exc:
            self.problems.append(f"the list of files: {exc}")
        for label, root in (
            (".intent", intent_root_for(repo_path)),
            (".specs", specs_root_for(repo_path)),
        ):
            found = {
                law_relpath(repo_path, path)
                for path in root.rglob("*")
                if path.suffix in _TEXT_FILES
            }
            if not found:
                self.problems.append(f"{label}: nothing to read at {root}")
            names |= found
        self.names = sorted(
            name
            for name in names
            if name.endswith(_TEXT_FILES) and "_machinery_floor" not in name
        )

    # ID: cff2c34a-2eb7-4ade-b9a3-f7bb83590c65
    def text(self, name: str) -> str:
        """The text of *name*; empty, and a problem, when it can't be read."""
        if name not in self._texts:
            try:
                self._texts[name] = law_path(self.repo_path, name).read_text(
                    encoding="utf-8", errors="replace"
                )
            except OSError as exc:
                self._texts[name] = None
                self.problems.append(f"{name}: {type(exc).__name__}")
        return self._texts[name] or ""

    # ID: 0615b417-95ce-4be1-bd9c-242bf000cc00
    def below(self, *folders: str) -> list[str]:
        """The names below these folders."""
        return [name for name in self.names if name.startswith(folders)]


@dataclass
# ID: 87d57fb1-aa46-41c8-bf3f-fa05f284ef2b
class OrderNames:
    """What the text of an order names."""

    files: list[str] = field(default_factory=list)
    """Existing files, in the order they were found."""
    words: set[str] = field(default_factory=set)
    """Names from code, such as ``some_function`` or ``SomeClass``."""
    unclear: list[str] = field(default_factory=list)
    """Names that fit too many files to say which one is meant."""
    groups: list[str] = field(default_factory=list)
    """Command groups of core-admin."""


# ID: 4fe93169-b7eb-45ff-b519-06a3fda30037
def names_in_order(order: str, repo: RepoTexts, graph: ImportGraph) -> OrderNames:
    """Find the files, code names and command groups *order* names."""
    order = order.replace("\\`", "`")
    quoted = _QUOTED.findall(order)
    names = OrderNames(words={w for w in _WORD.findall(order) if _from_code(w)})

    def _add(name: str, hits: list[str]) -> None:
        if len(hits) > _MOST_HITS:
            names.unclear.append(f"{name}: fits {len(hits)} files")
            return
        names.files.extend(hit for hit in hits if hit not in names.files)

    for path in dict.fromkeys(_PATH.findall(order)):
        _add(path, _files_called(path, repo.names))
    for item in quoted:
        if item.endswith("/"):
            inside = repo.below(item.removeprefix("./"))
            if len(inside) <= _MOST_HITS:  # a whole tree is not a named file
                _add(item, inside)
    for dotted in dict.fromkeys(_DOTTED.findall(order)):
        module = graph.named_file(dotted.removeprefix("src."))
        if module is not None and module.name != "__init__.py":
            _add(dotted, [module.relative_to(graph.repo_path).as_posix()])

    symbols = set(names.words)
    symbols.update(q for q in quoted if _WORD.fullmatch(q) and len(q) > 2)
    symbols.update(name for says in _CALLED_ONE for name in says.findall(order))
    for symbol, hits in _definitions(symbols, repo).items():
        _add(symbol, hits)

    folders = {
        name.removeprefix(f"{_COMMANDS_ROOT}/").split("/")[0]
        for name in repo.below(f"{_COMMANDS_ROOT}/")
        if name.count("/") > 3
    }
    mentioned = re.findall(r"core-admin\s+([a-z][a-z_-]+)", order)
    mentioned += re.findall(r"\b([a-z][a-z_-]+)`?\s+command group\b", order)
    mentioned += [q.split()[0] for q in quoted if re.fullmatch(r"[a-z-]+ [a-z -]+", q)]
    names.groups = sorted({g for g in mentioned if g.replace("-", "_") in folders})
    return names


# ID: 396020ea-7c3d-4abb-9659-c9f7d12efabf
def order_facts(names: OrderNames, repo: RepoTexts, graph: ImportGraph) -> list[str]:
    """The lines under FACTS."""
    lines: list[str] = []
    sources = [name for name in names.files if name.startswith("src/")]
    if sources:
        try:
            usage = _Usage(repo, graph)
            lines += [f"{name}: {usage.line(name)}" for name in sources]
        except Exception as exc:
            logger.warning("order facts: the look-up failed", exc_info=True)
            why = f"{type(exc).__name__}: {exc}"
            lines += [f"{name}: could not check: {why}" for name in sources]
    elif names.files:
        lines.append(
            "the order names no file under src/; it names " + ", ".join(names.files)
        )
    lines += [f"could not check: {unclear}" for unclear in names.unclear]
    if not lines:
        lines.append(NO_FILE)
    for group in names.groups:
        found, problems = existing_commands(group, repo)
        listed = ", ".join(name for name, _ in found) or "none found"
        lines.append(f"existing commands in core-admin {group}: {listed}")
        lines += [f"could not check: {problem}" for problem in problems]
    return lines


# ID: 7d61b47e-8561-4f0f-8cc7-3601397936ee
def existing_commands(
    group: str, repo: RepoTexts
) -> tuple[list[tuple[str, str]], list[str]]:
    """The commands of a core-admin group with their first line of help, and
    the files that could not be read."""
    found: list[tuple[str, str]] = []
    problems: list[str] = []
    for name in repo.below(f"{_COMMANDS_ROOT}/{group.replace('-', '_')}/"):
        if not name.endswith(".py"):
            continue
        try:
            tree = ast.parse(repo.text(name))
        except (SyntaxError, ValueError) as exc:
            problems.append(f"{name}: {exc}")
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for mark in node.decorator_list:
                if (
                    isinstance(mark, ast.Call)
                    and isinstance(mark.func, ast.Attribute)
                    and mark.func.attr == "command"
                ):
                    command = node.name.replace("_", "-")
                    if mark.args and isinstance(mark.args[0], ast.Constant):
                        command = str(mark.args[0].value)
                    about = (ast.get_docstring(node) or "").strip().split("\n")[0]
                    found.append((command, about))
    return sorted(found), problems


# ID: 77dcae1d-ad89-49f0-a215-ef3fa3da849f
def direct_users(name: str, graph: ImportGraph) -> list[str]:
    """The src/ files that import *name* or load it by name."""
    target = graph.repo_path / name
    return [
        path.relative_to(graph.repo_path).as_posix()
        for path in sorted(graph.src_root.rglob("*.py"))
        if path != target
        and target in (*graph.uses(path).imported, *graph.uses(path).named)
    ]


class _Usage:
    """Who uses a file, and whether a running part of CORE reaches it."""

    def __init__(self, repo: RepoTexts, graph: ImportGraph) -> None:
        self._repo, self._graph = repo, graph
        self._problems: list[str] = []
        self._reached: set[Path] | None = None
        self._entries: list[str] = []
        self._excludes: list[str] = []

        law: Any = IntentRepository(root=intent_root_for(graph.repo_path), strict=False)
        declared = graph.declared_modules(law)
        self._declared = declared.files
        self._problems += declared.problems
        params = _rule_params(law)
        if params is None:
            self._problems.append(f"the law has no entry points for {_UNUSED_RULE}")
            starts: set[Path] = set()
        else:
            self._entries = params["entry_points"]
            self._excludes = params.get("excludes", [])
            starts = graph.entry_files(self._entries)
            self._reached = graph.reachable(starts | set(self._declared))

        self._files = sorted(starts | set(graph.src_root.rglob("*.py")))
        unread = [f for f in self._files if graph.uses(f).error]
        self._problems += [
            f"{self._rel(f)} could not be read ({graph.uses(f).error})" for f in unread
        ]

    def _rel(self, path: Path) -> str:
        return path.relative_to(self._graph.repo_path).as_posix()

    # ID: 7925a2b1-561f-41a8-ad1c-acfdeae6ddc6
    def line(self, name: str) -> str:
        """What is known about the use of *name*, in one line."""
        if not name.endswith(".py"):
            return "could not check: only Python files are looked up"
        target = self._graph.repo_path / name
        uses = self._how_it_is_used(target)
        excluded = is_excluded(name, self._excludes)
        if uses:
            text = "; ".join(uses)
            if self._reached is None:
                return (
                    f"{text}; could not check whether a running part of CORE reaches it"
                )
            if target in self._reached:
                return text
            if excluded:
                return f"{text}; excluded from the unused-file check"
            if self._problems:
                return (
                    f"{text}; could not check whether a running part of CORE "
                    f"reaches it: {self._problems[0]}"
                )
            return f"{text}, but no running part of CORE reaches it"
        if self._problems:
            return f"could not check: {self._problems[0]}"
        if excluded:
            return "excluded from the unused-file check"
        return self._without_a_use(target)

    def _how_it_is_used(self, target: Path) -> list[str]:
        by_name: dict[Path, bool] = {}
        for path in self._files:
            found = self._graph.uses(path)
            if path != target and target in (*found.imported, *found.named):
                by_name[path] = target not in found.imported
        # Three names are shown: first those that a running part reaches.
        users = sorted(by_name, key=lambda f: (f not in (self._reached or ()), f))
        uses = []
        if users:
            shown = ", ".join(
                self._rel(f) + (" (loads it by its name)" if by_name[f] else "")
                for f in users[:3]
            )
            uses.append(f"used by {_count(users)}: {shown}")
        if target in self._declared:
            kind, _, where = self._declared[target].partition(" ")
            uses.append(f"declared as a {kind} in .intent/{where}")
        if self._rel(target) in self._entries:
            uses.append("an entry point of CORE")
        return uses

    def _without_a_use(self, target: Path) -> str:
        beside = [f for f in self._files if target in self._graph.uses(f).beside]
        if beside:
            return f"could not check: {self._rel(beside[0])} may import it by its bare name"
        tests: list[str] = []
        others: list[str] = []
        for name in self._repo.names:
            if name.startswith("src/") or not name.endswith(".py"):
                continue
            if target.stem not in self._repo.text(name):
                if any(p.startswith(f"{name}:") for p in self._repo.problems):
                    return f"could not check: {name} could not be read"
                continue
            found = self._graph.uses(self._graph.repo_path / name)
            if found.error:
                return f"could not check: {name} could not be read ({found.error})"
            if target in (*found.imported, *found.named):
                (tests if name.startswith("tests/") else others).append(name)
        if others:
            return f"no code in src/ uses this file; {', '.join(others[:3])} does"
        result = "only tests use this file" if tests else "no code uses this file"
        folder = next(
            (
                e
                for e in self._entries
                if self._rel(target).startswith(f"{e.rstrip('/')}/")
            ),
            None,
        )
        if folder:
            # Declared as a whole: some folders are loaded file by file.
            result += (
                f" by name; the law lists its whole folder {folder} as an entry point"
            )
        return result


def _rule_params(law: Any) -> dict[str, Any] | None:
    """Entry points and exclusions of the unused-file rule, from its mapping."""
    for _, document in law.iter_documents(under="enforcement/mappings"):
        rule = (document.get("mappings") or {}).get(_UNUSED_RULE)
        if rule and (rule.get("params") or {}).get("entry_points"):
            return rule["params"]
    return None


def _count(files: list[Path]) -> str:
    return "1 file" if len(files) == 1 else f"{len(files)} files"


def _from_code(word: str) -> bool:
    """A name from code: it has an underscore or inner capitals."""
    return len(word) > 4 and bool(
        "_" in word.strip("_") or re.search(r"[a-z][A-Z]", word)
    )


def _files_called(path: str, names: Iterable[str]) -> list[str]:
    path = path.removeprefix("./").lstrip("/")
    ends = [path]
    if "/src/" in path:  # a full path on some machine
        ends.append("src/" + path.rpartition("/src/")[2])
    for end in ends:
        hits = [name for name in names if name == end]
        hits = hits or [name for name in names if name.endswith(f"/{end}")]
        if hits:
            return hits
    return []


def _definitions(symbols: set[str], repo: RepoTexts) -> dict[str, list[str]]:
    """The src/ files that define each class or function, sorted by symbol."""
    found: dict[str, list[str]] = {}
    if not symbols:
        return found
    any_symbol = "|".join(map(re.escape, sorted(symbols)))
    line = re.compile(rf"^\s*(?:class|def|async def)\s+({any_symbol})\b", re.M)
    for name in repo.below("src/"):
        if name.endswith(".py"):
            for symbol in sorted(set(line.findall(repo.text(name)))):
                found.setdefault(symbol, []).append(name)
    return dict(sorted(found.items()))
