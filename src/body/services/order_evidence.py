# src/body/services/order_evidence.py
"""What an AI may read when it gives advice on an order.

Collected by rule, never chosen for one order: the repository's requirements, the files
the order names, the code that uses them, the decisions, papers and
constitution that mention something it names, and the commands in a command
group it names. At most ``LIMIT`` characters; what did not fit is listed.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from body.services.order_facts import (
    OrderNames,
    RepoTexts,
    direct_users,
    existing_commands,
)
from shared.utils.import_graph import ImportGraph


LIMIT = 60_000  # characters for the whole evidence
_WHOLE = 14_000  # a longer text is shown in parts
_REQUIREMENTS = ".intent/requirements/CORE-REQUIREMENTS.md"
_DECISIONS = ".specs/DECISIONS.md"
_LAW_TEXTS = (".specs/papers/", ".intent/constitution/")
_NOTES = 3_000  # kept free for the list of what is missing
_COMMANDS = 3_000
_TOO_SMALL = 1_500  # a shorter piece of a text says too little

_Section = tuple[str, str]


@dataclass(frozen=True)
# ID: 6238e920-2841-4315-979e-a941697a8f32
class Evidence:
    """The collected text, and what is not in it."""

    text: str
    left_out: list[str] = field(default_factory=list)
    """Left out or cut because of the length."""
    unread: list[str] = field(default_factory=list)
    """Sources that could not be read."""


# ID: 08d5cf47-83be-42c8-88e7-d57ba4e83bac
def gather_evidence(
    order: str, names: OrderNames, repo: RepoTexts, graph: ImportGraph
) -> Evidence:
    """Collect the evidence for *order*."""
    unread: list[str] = []
    for source, missing in (
        (_REQUIREMENTS, "no requirements found"),
        (_DECISIONS, "not found"),
    ):
        if source not in repo.names:
            unread.append(f"{source}: {missing}")

    words = {word for word in names.words if len(word) > 6}
    commands = set(re.findall(r"`([a-z]+(?: [a-z-]+)+)`", order))
    keys = words | commands | set(names.files) | set(re.findall(r"ADR-\d{3}", order))

    requirements = [("Requirements: " + _REQUIREMENTS, repo.text(_REQUIREMENTS))]
    named = [
        (f"File named in the request: {name}", _part(repo.text(name), words | commands))
        for name in names.files
    ]
    listed: list[_Section] = []
    for command_group in names.groups:
        found, _ = existing_commands(command_group, repo)
        lines = [f"core-admin {command_group} {name}: {about}" for name, about in found]
        listed.append(
            (f"Existing commands in the group: {command_group}", "\n".join(lines))
        )

    left_out: list[str] = []
    room = LIMIT - _NOTES
    sections: list[_Section] = []
    # Requirements and commands first; the rest shares what is left.
    for group, space in ((requirements, room // 4), (listed, _COMMANDS)):
        sections += _fit(group, space, left_out)
    room -= _size(sections)
    for group, share in (
        (named, 0.45),
        (_users(names, repo, graph), 0.25),
        (_decisions(repo, keys), 0.15),
        (_law(repo, keys, names.files), 0.15),
    ):
        sections += _fit(group, int(room * share), left_out)

    unread += repo.problems
    text = "".join(_render(section) for section in sections)
    for title, items in (
        ("Could not be read", unread),
        ("Left out or cut for length", left_out),
    ):
        text += _render((title, _cut("\n".join(items) or "nothing", _NOTES // 2 - 100)))
    return Evidence(text=text, left_out=left_out, unread=unread)


def _users(names: OrderNames, repo: RepoTexts, graph: ImportGraph) -> list[_Section]:
    """The code that uses a named file or class, most matches first."""
    wanted: dict[str, set[str]] = {}
    for name in names.files:
        if name.startswith("src/") and name.endswith(".py"):
            module = name.removeprefix("src/").removesuffix(".py").replace("/", ".")
            for user in direct_users(name, graph):
                wanted.setdefault(user, set()).update({module, module.split(".")[-1]})
    classes = {word for word in names.words if word[0].isupper()}
    if classes:
        any_class = re.compile(rf"\b(?:{'|'.join(map(re.escape, sorted(classes)))})\b")
        for user in repo.below("src/"):
            if user.endswith(".py"):
                found = set(any_class.findall(repo.text(user)))
                if found:
                    wanted.setdefault(user, set()).update(found)
    ranked = sorted(wanted.items(), key=lambda item: (-len(item[1]), item[0]))
    return [
        (f"Uses it: {user}", _part(repo.text(user), found, around=25))
        for user, found in ranked
        if user not in names.files
    ]


def _decisions(repo: RepoTexts, keys: set[str]) -> list[_Section]:
    entries = re.split(r"(?=^## ADR-)", repo.text(_DECISIONS), flags=re.M)[1:]
    return _mentions(
        [(f"Decision: {entry.splitlines()[0][3:]}", entry) for entry in entries], keys
    )


def _law(repo: RepoTexts, keys: set[str], named: list[str]) -> list[_Section]:
    texts = [n for n in repo.below(*_LAW_TEXTS) if n not in named]
    return _mentions([(f"Paper or law: {n}", repo.text(n)) for n in texts], keys)


def _mentions(sections: Iterable[_Section], keys: set[str]) -> list[_Section]:
    """The sections that mention one of *keys*, most matches first."""
    found = []
    for title, body in sections:
        hits = {key for key in keys if key in body}
        if hits:
            found.append((len(hits), title, _part(body, hits, around=6)))
    found.sort(key=lambda item: -item[0])
    return [(title, body) for _, title, body in found]


def _part(body: str, wanted: set[str], around: int = 12) -> str:
    """*body* when it is short, else its lines around the *wanted* words."""
    if len(body) <= _WHOLE:
        return body
    lines = body.split("\n")
    keep: set[int] = set()
    for number, line in enumerate(lines):
        if any(word in line for word in wanted):
            keep.update(
                range(max(0, number - around), min(len(lines), number + around + 1))
            )
    if not keep:  # nothing to go by: its beginning
        return _cut(body, _WHOLE)
    shown, last = [], -1
    for number in sorted(keep):
        if number != last + 1:
            shown.append("[...]")
        shown.append(f"{number + 1}: {lines[number]}")
        last = number
    return "\n".join(shown)


def _fit(group: list[_Section], space: int, left_out: list[str]) -> list[_Section]:
    """As much of *group* as fits in *space*; the rest is noted."""
    fitted = []
    for title, body in group:
        head = len(_render((title, "")))
        if head + len(body) > space:
            left_out.append(title)
            if space - head < _TOO_SMALL:
                continue
            body = _cut(body, space - head)
        fitted.append((title, body))
        space -= head + len(body)
    return fitted


def _render(section: _Section) -> str:
    return f"\n===== {section[0]}\n{section[1]}\n"


def _size(sections: list[_Section]) -> int:
    return sum(len(_render(section)) for section in sections)


def _cut(text: str, most: int) -> str:
    mark = "\n[cut here]"
    return text if len(text) <= most else text[: most - len(mark)] + mark
