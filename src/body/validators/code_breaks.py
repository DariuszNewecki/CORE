# src/body/validators/code_breaks.py

"""Small faults put into one function on purpose, to try a test on (#1706).

A test that passes says little: it may never look at what the function does.
It is worth keeping when it fails on a broken version of the function. This
module makes those versions, as text; it runs nothing and writes nothing.

The same source always gives the same breaks in the same order. They are taken
in turn from the branches of the function, the failure branches first, because
those are what a test tends to leave out. Within a branch the order is: a
condition turned around, a comparison changed, a ``raise`` removed, a return
value changed, an ``except`` result changed.

Known limit: a break can leave the behaviour as it was (a boundary that no
input reaches). No test can notice that one, so all of them is never asked for.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass, field

from shared.utils.test_gen_utils import find_symbol_node


_CONDITION, _COMPARISON, _RAISE, _RETURN, _EXCEPT = range(5)

_Function = ast.FunctionDef | ast.AsyncFunctionDef

# The exact opposites come first: on a whole condition or a whole return value
# such a change is the same as turning it around, and is not made twice.
_OPPOSITE: dict[type[ast.cmpop], type[ast.cmpop]] = {
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.Is: ast.IsNot,
    ast.IsNot: ast.Is,
    ast.In: ast.NotIn,
    ast.NotIn: ast.In,
}
_BOUNDARY: dict[type[ast.cmpop], type[ast.cmpop]] = {
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
}
_SHOWN_CHARS = 120


@dataclass(frozen=True)
# ID: 0989e9f9-8ddb-4636-a712-31a5a585560d
class CodeBreak:
    """One broken version of a source file."""

    line: int
    change: str
    source: str


@dataclass(frozen=True)
class _Change:
    kind: int
    start: ast.expr | ast.stmt
    end: ast.expr | ast.stmt
    new: str
    text: str


@dataclass
class _Branch:
    fails: bool = False
    in_except: bool = False
    changes: list[_Change] = field(default_factory=list)


# ID: 6b808104-1520-4ee8-8c55-69fec5825c0a
def find_breaks(source: str, symbol_name: str, limit: int) -> list[CodeBreak]:
    """At most *limit* broken versions of *source*, each with one change inside
    *symbol_name* (``function``, ``Class`` or ``Class.method``; of a class, all
    its methods). Empty when nothing in it can be broken or it is not there."""
    symbol = find_symbol_node(ast.parse(source), symbol_name)
    if symbol is None:
        return []
    branches = _Branches(source)
    branches.add_definition(symbol)
    breaks: list[CodeBreak] = []
    for change in _in_turn(branches.found):
        if len(breaks) >= limit:
            break
        broken = _apply(source, change)
        if broken is not None:
            breaks.append(CodeBreak(change.start.lineno, change.text, broken))
    return breaks


def _in_turn(branches: list[_Branch]) -> Iterator[_Change]:
    """The first change of every branch, then the second of every branch, ..."""
    ordered = sorted(branches, key=lambda b: not b.fails)
    queues = [sorted(b.changes, key=lambda c: c.kind) for b in ordered]
    for turn in range(max((len(q) for q in queues), default=0)):
        for queue in queues:
            if turn < len(queue):
                yield queue[turn]


class _Branches:
    """Collects the possible changes, per branch, in the order of the source."""

    def __init__(self, source: str) -> None:
        self._source = source
        self._generator = False
        self.found: list[_Branch] = []

    # ID: f53efef3-8071-460b-aadc-e39255b9bb27
    def add_definition(self, node: _Function | ast.ClassDef) -> None:
        """A function, or every method of a class."""
        if isinstance(node, ast.ClassDef):
            for child in node.body:
                if isinstance(child, _Function | ast.ClassDef):
                    self.add_definition(child)
            return
        outer, self._generator = self._generator, _is_generator(node)
        self._block(node.body)
        self._generator = outer

    def _block(self, body: list[ast.stmt], in_except: bool = False) -> _Branch:
        branch = _Branch(
            fails=in_except or any(_is_failure(s) for s in body), in_except=in_except
        )
        self.found.append(branch)
        for statement in body:
            self._statement(statement, branch)
        return branch

    def _statement(self, node: ast.stmt, branch: _Branch) -> None:
        match node:
            case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.ClassDef():
                self.add_definition(node)
            case ast.If() | ast.While():
                self._condition(node.test, branch)
                self._block(node.body)
                self._block(node.orelse)
            case ast.For() | ast.AsyncFor():
                self._expressions(node.iter, branch)
                self._block(node.body)
                self._block(node.orelse)
            case ast.With() | ast.AsyncWith():
                for item in node.items:
                    self._expressions(item.context_expr, branch)
                for statement in node.body:
                    self._statement(statement, branch)
            case ast.Try() | ast.TryStar():
                for statement in node.body:
                    self._statement(statement, branch)
                for handler in node.handlers:
                    self._handler(handler)
                for statement in [*node.orelse, *node.finalbody]:
                    self._statement(statement, branch)
            case ast.Match():
                self._expressions(node.subject, branch)
                for case in node.cases:
                    self._block(case.body)
            case ast.Raise():
                text = f"{self._shown(node)} was removed"
                branch.changes.append(_Change(_RAISE, node, node, "pass", text))
            case ast.Return():
                self._return(node, branch)
            case ast.AnnAssign():
                if node.value is not None:
                    self._expressions(node.value, branch)
            case _:
                self._expressions(node, branch)

    def _condition(self, test: ast.expr, branch: _Branch) -> None:
        turned = not isinstance(test, ast.Constant)
        if turned:
            self._turn_around(test, branch, _CONDITION, "the condition")
        self._expressions(test, branch, turned=turned)

    def _turn_around(
        self, node: ast.expr, branch: _Branch, kind: int, what: str
    ) -> None:
        new = f"(not ({ast.unparse(node)}))"
        text = f"{what} {self._shown(node)} was turned around"
        branch.changes.append(_Change(kind, node, node, new, text))

    def _expressions(
        self, top: ast.AST, branch: _Branch, *, turned: bool = False
    ) -> None:
        """Conditions and comparisons inside an expression. *turned*: *top* itself
        was turned around already."""
        done: set[ast.AST] = {top} if turned else set()
        for node in ast.walk(top):  # a condition comes before what is in it
            if isinstance(node, ast.IfExp) and not isinstance(node.test, ast.Constant):
                done.add(node.test)
                self._turn_around(node.test, branch, _CONDITION, "the condition")
            elif isinstance(node, ast.comprehension):
                done.update(node.ifs)
                for test in node.ifs:
                    self._turn_around(test, branch, _CONDITION, "the condition")
            elif isinstance(node, ast.Compare):
                self._comparison(node, branch, turned=node in done)

    def _comparison(self, node: ast.Compare, branch: _Branch, *, turned: bool) -> None:
        old = type(node.ops[0])
        if old in _OPPOSITE:
            if turned and len(node.ops) == 1:
                return
            operator = _OPPOSITE[old]
        else:
            operator = _BOUNDARY[old]
        changed = ast.Compare(node.left, [operator(), *node.ops[1:]], node.comparators)
        new = ast.unparse(changed)
        text = f"the comparison {self._shown(node)} became `{_short(new)}`"
        branch.changes.append(_Change(_COMPARISON, node, node, f"({new})", text))

    def _return(self, node: ast.Return, branch: _Branch) -> None:
        value = node.value
        if value is None:
            return
        kind, what = _RETURN, "the return value"
        if branch.in_except:
            kind, what = _EXCEPT, "the result of the except branch"
        turned = _is_true_or_false(value)
        self._expressions(value, branch, turned=turned)
        if self._generator:
            return
        if turned:
            self._turn_around(value, branch, kind, what)
            return
        new = _other_value(value)
        text = f"{what} {self._shown(value)} became `{_short(new)}`"
        branch.changes.append(_Change(kind, value, value, new, text))

    def _handler(self, handler: ast.ExceptHandler) -> None:
        branch = self._block(handler.body, in_except=True)
        if any(
            isinstance(n, ast.Raise) or (isinstance(n, ast.Return) and n.value)
            for statement in handler.body
            for n in ast.walk(statement)
        ):
            return
        # It only logs, sets something or goes on: let the error through.
        text = "the except branch no longer handles the error but raises it"
        branch.changes.append(
            _Change(_EXCEPT, handler.body[0], handler.body[-1], "raise", text)
        )

    def _shown(self, node: ast.AST) -> str:
        return f"`{_short(ast.get_source_segment(self._source, node) or '')}`"


def _short(text: str) -> str:
    line = " ".join(text.split())
    return line if len(line) <= _SHOWN_CHARS else line[: _SHOWN_CHARS - 3] + "..."


def _is_generator(function: _Function) -> bool:
    return any(isinstance(n, ast.Yield | ast.YieldFrom) for n in ast.walk(function))


def _is_failure(statement: ast.stmt) -> bool:
    """A raise, or a return that says no: False, None, or ``ok=False``."""
    if isinstance(statement, ast.Raise):
        return True
    if not isinstance(statement, ast.Return):
        return False
    value = statement.value
    if isinstance(value, ast.Call):
        return any(
            k.arg == "ok" and isinstance(k.value, ast.Constant) and not k.value.value
            for k in value.keywords
        )
    return isinstance(value, ast.Constant) and value.value in (False, None)


def _is_true_or_false(value: ast.expr) -> bool:
    return (
        isinstance(value, ast.Compare)
        or (isinstance(value, ast.Constant) and isinstance(value.value, bool))
        or (isinstance(value, ast.UnaryOp) and isinstance(value.op, ast.Not))
    )


def _other_value(value: ast.expr) -> str:
    if not isinstance(value, ast.Constant):
        return "None"
    old = value.value
    if isinstance(old, int | float):
        return repr(old + 1)
    if isinstance(old, str):
        return repr(old + "_broken")
    return "'broken'" if old is None else "None"


def _apply(source: str, change: _Change) -> str | None:
    """*source* with the change made, or None if that is no other valid Python."""
    data = source.encode("utf-8")
    starts = [0]
    for line in data.split(b"\n"):
        starts.append(starts[-1] + len(line) + 1)
    first, last = change.start, change.end
    begin = starts[first.lineno - 1] + first.col_offset
    if last.end_lineno is None or last.end_col_offset is None:
        return None
    end = starts[last.end_lineno - 1] + last.end_col_offset
    broken = (data[:begin] + change.new.encode("utf-8") + data[end:]).decode("utf-8")
    try:
        same = ast.dump(ast.parse(broken)) == ast.dump(ast.parse(source))
    except (SyntaxError, ValueError):
        return None
    return None if same else broken
