# src/will/remediation/approved_example.py
"""
One piece of CORE's own code that does what a violation wanted, the approved way.

The choice is fixed, so that the same source gives the same example (#1690):

1. Files: those the rule covers, in the layer of the violating file
   (``src/<layer>/``), that have no finding for the rule. A file the rule
   exempts is no example: it may do the forbidden thing.
2. Same kind of thing: for a violation in an ``except``, another ``except`` that
   names its exceptions; for anything else, a call on one of CORE's own objects:
   the object is named after a class in ``src/`` that has the called method
   (``git_service.get_current_commit()``, ``GitService``).
   A call counts by the words its name shares with the violation: the violating
   statement, the function around it and the finding's message; for a forbidden
   import, the imported names and what the file does with them. All words of the
   called name must be shared, or two words in total; less is chance.
   - A word is worth more the fewer call names of the layer have it, and half
     when only the object's name has it.
   - The sum is multiplied by the number of shared words, by the part of the
     called name that is shared, and by the logarithm of the number of files that
     make the same call: the approved way is the one many files use.
3. The best call wins; then the shortest function around it; then the path and
   the line.

Nothing is made up: no such code, no example.
"""

from __future__ import annotations

import ast
import math
import re
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import partial
from pathlib import Path


# Longer functions would bury the one call that matters.
_MAX_LINES = 40

_Function = ast.FunctionDef | ast.AsyncFunctionDef


@dataclass(frozen=True)
class _Site:
    """A place in the code that may serve as the example."""

    path: str
    line: int
    first: int
    last: int
    receiver: frozenset[str] = frozenset()
    called: frozenset[str] = frozenset()


# ID: 4c1a7e90-2d5b-4b36-8b1f-7e0f3a9c6d15
def find_example(
    repo_root: Path,
    source: str,
    line: int | None,
    message: str,
    clean_files: Iterable[str],
) -> str | None:
    """The example for the violation at *line* of *source*, with where it is
    from; None when *clean_files* hold nothing of the kind."""
    # Some engines give the place only in the message: "<path>:<line> - <text>".
    placed = re.match(r"\S+\.py:(\d+) - (.*)", message, re.DOTALL)
    if placed:
        line, message = line or int(placed[1]), placed[2]
    tree = ast.parse(source)
    statement, function = _violation(tree, line)
    if isinstance(statement, ast.ExceptHandler):
        site = _best_handler(_sites(repo_root, clean_files, _handlers))
    else:
        if isinstance(statement, (ast.Import, ast.ImportFrom)):
            wanted = _words(" ".join(_uses(tree, statement)))
        else:
            wanted = _words(message)
            if statement is not None:
                # Of a block, the first line: the rest was not flagged.
                wanted |= _words(ast.unparse(statement).splitlines()[0])
            if function is not None:
                wanted |= _words(function.name)
        calls = partial(_calls, _own_methods(repo_root / "src"))
        site = _best_call(_sites(repo_root, clean_files, calls), wanted)
    if site is None:
        return None
    text = (repo_root / site.path).read_text(encoding="utf-8")
    return "\n".join(
        [
            f"# {site.path}, line {site.line}",
            *_imports_used(ast.parse(text), site),
            *text.splitlines()[site.first - 1 : site.last],
        ]
    )


def _imports_used(tree: ast.Module, site: _Site) -> list[str]:
    """The file's import of every name the example uses: without it, the AI
    would have to guess where an object comes from."""
    used = {
        node.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Name) and site.first <= node.lineno <= site.last
    }
    lines = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if site.first <= node.lineno <= site.last:
            continue
        names = [a for a in node.names if (a.asname or a.name).split(".")[0] in used]
        if names:
            kept: ast.stmt = ast.Import(names)
            if isinstance(node, ast.ImportFrom):
                kept = ast.ImportFrom(node.module, names, node.level)
            lines.append(ast.unparse(kept))
    return lines


def _violation(
    tree: ast.Module, line: int | None
) -> tuple[ast.stmt | ast.ExceptHandler | None, _Function | None]:
    """The innermost statement (or ``except``) at *line* and its function."""
    statement: ast.stmt | ast.ExceptHandler | None = None
    function: _Function | None = None
    if line is None:
        return None, None
    for node in ast.walk(tree):  # outer nodes come first
        if not isinstance(node, (ast.stmt, ast.ExceptHandler)):
            continue
        if node.lineno <= line <= (node.end_lineno or node.lineno):
            if isinstance(node, _Function):
                function = node
            statement = node
    return statement, function


def _uses(tree: ast.Module, imported: ast.Import | ast.ImportFrom) -> list[str]:
    """The names an import brings in, and each ``name.attribute`` read of them."""
    names = {(a.asname or a.name).split(".")[0] for a in imported.names}
    return [*sorted(names)] + [
        ast.unparse(node)
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id in names
    ]


def _words(text: str) -> set[str]:
    """``FileHandler.write_text`` gives file, handler, write, text."""
    parts = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", text)
    return {p.lower() for p in parts if len(p) > 1}


def _sites(
    repo_root: Path,
    files: Iterable[str],
    find: Callable[[str, _Function], list[_Site]],
) -> list[_Site]:
    sites: list[_Site] = []
    for path in sorted(files):
        try:
            tree = ast.parse((repo_root / path).read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeDecodeError):
            continue
        for function in ast.walk(tree):
            if isinstance(function, _Function):
                sites += find(path, function)
    return [s for s in sites if s.last - s.first < _MAX_LINES]


def _own_methods(src_root: Path) -> dict[str, set[str]]:
    """The methods of every class in CORE's source, by the class name as an
    object would be named: ``GitService`` is ``git_service``."""
    methods: dict[str, set[str]] = {}
    for path in sorted(src_root.rglob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", node.name).lower()
                methods.setdefault(name, set()).update(
                    m.name for m in node.body if isinstance(m, _Function)
                )
    return methods


def _span(function: _Function) -> tuple[int, int]:
    first = min([function.lineno, *(d.lineno for d in function.decorator_list)])
    return first, function.end_lineno or function.lineno


def _handlers(path: str, function: _Function) -> list[_Site]:
    first, last = _span(function)
    return [
        _Site(path, node.lineno, first, last)
        for node in ast.walk(function)
        if isinstance(node, ast.ExceptHandler)
        and node.type is not None
        and ast.unparse(node.type) not in ("Exception", "BaseException")
    ]


def _calls(own: dict[str, set[str]], path: str, function: _Function) -> list[_Site]:
    first, last = _span(function)
    sites = []
    for node in ast.walk(function):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        target = node.func.value
        if not isinstance(target, (ast.Name, ast.Attribute)):
            continue
        name = ast.unparse(target).split(".")[-1].strip("_")
        if node.func.attr in own.get(name, ()):
            receiver = frozenset(_words(name))
            called = frozenset(_words(node.func.attr))
            sites.append(_Site(path, node.lineno, first, last, receiver, called))
    return sites


def _order(site: _Site) -> tuple[int, str, int]:
    return site.last - site.first, site.path, site.line


def _best_handler(sites: list[_Site]) -> _Site | None:
    return min(sites, key=_order, default=None)


def _best_call(sites: list[_Site], wanted: set[str]) -> _Site | None:
    names = {(s.receiver, s.called) for s in sites}
    spread = Counter(word for r, c in names for word in r | c)
    files: dict[tuple[frozenset[str], frozenset[str]], set[str]] = {}
    for site in sites:
        files.setdefault((site.receiver, site.called), set()).add(site.path)

    def _worth(words: Iterable[str]) -> float:
        return sum(math.log(1 + len(names) / spread[word]) for word in words)

    def _score(site: _Site) -> float:
        shared = _worth(site.called & wanted)
        about_it = shared / _worth(site.called)
        by_object = _worth((site.receiver - site.called) & wanted) / 2
        used_by = len(files[site.receiver, site.called])
        words = len((site.called | site.receiver) & wanted)
        return (shared + by_object) * words * about_it * math.log(1 + used_by)

    return min(
        (
            s
            for s in sites
            if s.called & wanted
            and (s.called <= wanted or len((s.called | s.receiver) & wanted) > 1)
        ),
        key=lambda s: (-_score(s), _order(s)),
        default=None,
    )
