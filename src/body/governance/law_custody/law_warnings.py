# src/body/governance/law_custody/law_warnings.py
"""
The D5 warnings CORE computes for a law proposal (ADR-170 D5).

Computed from the bytes alone, old against new -- no repository code runs:
- a rule added or removed (``.intent/rules/**/*.json``);
- a rule's enforcement level changed, lowering marked as weakening;
- a ``scope.excludes`` or ``governed_exclusions`` entry added, or
  ``applies_to`` narrowed (``.intent/enforcement/mappings/**/*.yaml``);
- a rule's check changed (``engine``, ``params`` or
  ``requires_findings_from``), whose direction bytes cannot tell (#1541
  for the bundled packs, #1640 for the repository's own mappings);
- a symbol added to the dead-code baseline (#1392: an exemption by
  another name);
- the constitutional core touched (always flagged);
- for the bundled rule packs (``src/shared/_packs/``, what adopters
  install), the same rule, scope and check comparison (#1541);
- ``CLAUDE.md`` or ``.claude/`` changed: the assistant's own contract.

A rule or mapping moved to another file is compared with what it was in the
old file: a move alone is no warning, a rule lowered on the way is (#1640).

Meaning-level consequences cannot be computed; the proposer declares them
(``proposal.declared_warnings``), and ``law apply`` shows both lists.

CONSTITUTIONAL ALIGNMENT:
- Pure: inputs are bytes, output is a list. No I/O.
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any

import yaml

from shared.models.dead_code_baseline import BaselineEntry, parse_baseline


_CONSTITUTIONAL_CORE = (
    ".intent/constitution/",
    ".intent/META/",
    ".intent/rules/governance/",
    ".intent/custody/",
)
_LEVELS = {"advisory": 0, "reporting": 1, "blocking": 2}
DEAD_CODE_BASELINE = ".intent/enforcement/config/dead_code_baseline.yaml"
PACKS_DIR = "src/shared/_packs/"


def _is_rules(path: str) -> bool:
    return path.startswith(".intent/rules/") and path.endswith(".json")


def _is_mapping(path: str) -> bool:
    return path.startswith(".intent/enforcement/mappings/") and path.endswith(
        (".yaml", ".yml")
    )


# ID: 3f9c2b7e-6a41-4d8e-9b25-7c0e1d4a8f63
def judged(path: str) -> bool:
    """Whether compute_warnings judges *path*'s content (rules, enforcement
    mappings, the dead-code baseline), not only that it changed."""
    return _is_rules(path) or _is_mapping(path) or path == DEAD_CODE_BASELINE


@dataclass(frozen=True)
# ID: ff1326c7-93f2-474f-86eb-05c3757f3ded
class LawWarning:
    """One computed warning. ``weakening`` marks a lowered enforcement level."""

    category: str
    path: str
    message: str
    weakening: bool = False

    # ID: e4f0d9f2-0d10-4885-90b9-780ef58af799
    def as_dict(self) -> dict[str, Any]:
        """JSON form, as recorded in the ledger line."""
        return {
            "category": self.category,
            "path": self.path,
            "message": self.message,
            "weakening": self.weakening,
        }


def _rules(data: bytes | None) -> dict[str, str]:
    """Map rule id -> enforcement level for a rules JSON document."""
    if data is None:
        return {}
    try:
        doc = json.loads(data)
    except (ValueError, UnicodeDecodeError):
        return {}
    rules = doc.get("rules") if isinstance(doc, dict) else None
    out: dict[str, str] = {}
    for rule in rules if isinstance(rules, list) else []:
        if isinstance(rule, dict) and isinstance(rule.get("id"), str):
            out[rule["id"]] = str(rule.get("enforcement", ""))
    return out


def _mapping_entries(node: Any) -> Iterator[tuple[str, dict[str, Any]]]:
    """Yield (rule id, mapping) for every dict that declares an ``engine``."""
    if isinstance(node, dict):
        for key, value in node.items():
            if isinstance(value, dict) and "engine" in value:
                yield str(key), value
            else:
                yield from _mapping_entries(value)


def _mappings(data: bytes | None) -> dict[str, dict[str, Any]]:
    """Map rule id -> its mapping entry for an enforcement-mapping document."""
    if data is None:
        return {}
    try:
        return dict(_mapping_entries(yaml.safe_load(data)))
    except (yaml.YAMLError, UnicodeDecodeError):
        return {}


def _scope(mapping: dict[str, Any]) -> tuple[set[str], set[str]]:
    """(applies_to, excludes) of one mapping entry.

    A ``governed_exclusions`` entry's ``file`` counts as an exclude: the
    audit honours it exactly like one (enforcement_mapping.schema.json)."""
    raw_scope = mapping.get("scope")
    scope: dict[str, Any] = raw_scope if isinstance(raw_scope, dict) else {}
    applies = scope.get("applies_to") or []
    excludes = scope.get("excludes") or []
    governed = mapping.get("governed_exclusions") or []
    excluded = {str(x) for x in excludes} if isinstance(excludes, list) else set()
    if isinstance(governed, list):
        excluded |= {
            str(e["file"]) for e in governed if isinstance(e, dict) and "file" in e
        }
    return {str(x) for x in applies} if isinstance(applies, list) else set(), excluded


def _check(mapping: dict[str, Any]) -> tuple[Any, Any, Any]:
    """What the check looks for: engine, params, and the rules whose findings
    pre-select its files (a file they do not flag is not examined)."""
    return (
        mapping.get("engine"),
        mapping.get("params") or {},
        mapping.get("requires_findings_from") or [],
    )


def _level_warnings(
    path: str, before: dict[str, str], after: dict[str, str]
) -> list[LawWarning]:
    found: list[LawWarning] = []
    for rule_id in sorted(after.keys() - before.keys()):
        found.append(
            LawWarning("rule_added", path, f"rule {rule_id} added ({after[rule_id]})")
        )
    for rule_id in sorted(before.keys() - after.keys()):
        found.append(
            LawWarning(
                "rule_removed",
                path,
                f"rule {rule_id} removed (was {before[rule_id]})",
                weakening=True,
            )
        )
    for rule_id in sorted(before.keys() & after.keys()):
        was, now = before[rule_id], after[rule_id]
        if was != now:
            lowered = _LEVELS.get(now, -1) < _LEVELS.get(was, -1)
            found.append(
                LawWarning(
                    "enforcement_changed",
                    path,
                    f"rule {rule_id}: {was} -> {now}"
                    + (" (WEAKENING)" if lowered else ""),
                    weakening=lowered,
                )
            )
    return found


def _mapping_warnings(
    path: str, before: dict[str, dict[str, Any]], after: dict[str, dict[str, Any]]
) -> list[LawWarning]:
    """Scopes narrowed or excluded, mappings removed, and checks changed. A
    changed check is listed as weakening because the bytes cannot say which
    way it went."""
    found: list[LawWarning] = []
    for rule_id in sorted(after):
        old_applies, old_excludes = _scope(before.get(rule_id, {}))
        new_applies, new_excludes = _scope(after[rule_id])
        for entry in sorted(new_excludes - old_excludes):
            found.append(
                LawWarning(
                    "exclude_added",
                    path,
                    f"{rule_id}: excludes gains {entry}",
                    weakening=True,
                )
            )
        if rule_id in before:
            for entry in sorted(old_applies - new_applies):
                found.append(
                    LawWarning(
                        "applies_to_narrowed",
                        path,
                        f"{rule_id}: applies_to loses {entry}",
                        weakening=True,
                    )
                )
            if _check(before[rule_id]) != _check(after[rule_id]):
                found.append(
                    LawWarning(
                        "check_changed",
                        path,
                        f"{rule_id}: check changed (engine or params); "
                        "may narrow what it finds",
                        weakening=True,
                    )
                )
    for rule_id in sorted(before.keys() - after.keys()):
        found.append(
            LawWarning(
                "mapping_removed",
                path,
                f"{rule_id}: enforcement mapping removed",
                weakening=True,
            )
        )
    return found


def _baseline(data: bytes | None) -> dict[str, BaselineEntry]:
    if data is None:
        return {}
    try:
        return parse_baseline(yaml.safe_load(data))
    except (yaml.YAMLError, UnicodeDecodeError, ValueError):
        return {}


def _baseline_warnings(
    path: str, old: bytes | None, new: bytes | None
) -> list[LawWarning]:
    """A symbol added, or an entry's end date moved later or dropped: each
    lets a dead-code finding stay hidden longer."""
    before, after = _baseline(old), _baseline(new)
    found = []
    for symbol in sorted(after):
        if symbol not in before:
            found.append(
                LawWarning(
                    "baseline_added",
                    path,
                    f"dead-code baseline gains {symbol}",
                    weakening=True,
                )
            )
            continue
        was, now = before[symbol].until, after[symbol].until
        if was is not None and (now is None or now > was):
            found.append(
                LawWarning(
                    "baseline_extended",
                    path,
                    f"dead-code baseline keeps {symbol} until {now or 'no date'} "
                    f"(was {was})",
                    weakening=True,
                )
            )
    return found


def _follow_moves[T](
    before: dict[str, dict[str, T]], after: dict[str, dict[str, T]]
) -> None:
    """Carry each id that left one file and arrived in another to its new file
    in *before*, so a move is compared entry against entry, not reported as
    a removal and an addition (#1640). Both map path -> {rule id: entry}."""
    left: dict[str, list[str]] = {}
    for path in sorted(before):
        for rule_id in before[path].keys() - after[path].keys():
            left.setdefault(rule_id, []).append(path)
    arrivals = [
        (path, rule_id)
        for path in after
        for rule_id in after[path].keys() - before[path].keys()
        if rule_id in left
    ]
    for path, rule_id in arrivals:
        before[path][rule_id] = before[left[rule_id][0]][rule_id]
    for rule_id in {rule_id for _, rule_id in arrivals}:
        for path in left[rule_id]:
            del before[path][rule_id]


# ID: 40b31086-08ea-42a0-ad42-1d56aa0f181c
def compute_warnings(
    old: Mapping[str, bytes | None], new: Mapping[str, bytes | None]
) -> list[LawWarning]:
    """D5 warnings for every path in *new* (``None`` = removed / absent).

    *old* holds the current bytes of each path (``None`` when it does not
    exist yet). The constitutional core is listed first, then the
    assistant's contract, then rule and scope changes.
    """
    core: list[LawWarning] = []
    contract: list[LawWarning] = []
    changes: list[LawWarning] = []
    changed = [p for p in sorted(new) if old.get(p) != new[p]]
    rule_files = [p for p in changed if _is_rules(p)]
    mapping_files = [p for p in changed if _is_mapping(p)]
    old_rules = {p: _rules(old.get(p)) for p in rule_files}
    new_rules = {p: _rules(new[p]) for p in rule_files}
    old_mappings = {p: _mappings(old.get(p)) for p in mapping_files}
    new_mappings = {p: _mappings(new[p]) for p in mapping_files}
    _follow_moves(old_rules, new_rules)
    _follow_moves(old_mappings, new_mappings)
    for path in changed:
        if path.startswith(_CONSTITUTIONAL_CORE):
            core.append(
                LawWarning("constitutional_core", path, "constitutional core changed")
            )
        if path == "CLAUDE.md" or path.startswith(".claude/"):
            contract.append(
                LawWarning(
                    "assistant_contract", path, "the assistant's own contract or hook"
                )
            )
        if path in old_rules:
            changes.extend(_level_warnings(path, old_rules[path], new_rules[path]))
        if path in old_mappings:
            changes.extend(
                _mapping_warnings(path, old_mappings[path], new_mappings[path])
            )
        if path == DEAD_CODE_BASELINE:
            changes.extend(_baseline_warnings(path, old.get(path), new[path]))
    return core + contract + changes


# ID: 0d7a5e31-4c86-4f2b-b8d9-61e3f7a2c054
def readable(path: str, data: bytes) -> bool:
    """Whether *data*, a file ``judged`` accepts, can be parsed. The warnings
    read an unparsable file as empty; a caller that must not say "nothing
    changed" about one asks this first."""
    try:
        json.loads(data) if _is_rules(path) else yaml.safe_load(data)
    except (ValueError, yaml.YAMLError):
        return False
    return True


# ID: bb1ed920-e9d3-4ecc-a689-1c112f40d428
def is_pack(path: str) -> bool:
    """Whether *path* is a bundled rule pack (#1541)."""
    return path.startswith(PACKS_DIR) and path.endswith((".yaml", ".yml"))


def _pack(data: bytes | None) -> dict[str, Any]:
    if data is None:
        return {}
    try:
        doc = yaml.safe_load(data)
    except (yaml.YAMLError, UnicodeDecodeError):
        return {}
    return doc if isinstance(doc, dict) else {}


def _pack_levels(doc: dict[str, Any]) -> dict[str, str]:
    rules = doc.get("rules")
    return {
        rule["id"]: str(rule.get("enforcement", ""))
        for rule in (rules if isinstance(rules, list) else [])
        if isinstance(rule, dict) and isinstance(rule.get("id"), str)
    }


# ID: dc5952ff-e15b-46b3-9ae3-1b7c8897a9f2
def pack_warnings(path: str, old: bytes | None, new: bytes | None) -> list[LawWarning]:
    """Warnings for one bundled rule pack, live (*old*) against candidate
    (*new*): rules removed or lowered, scopes narrowed or excluded, mappings
    removed; and a rule whose check changed, which may narrow it and is
    listed as weakening because the bytes cannot say which way it went."""
    if old == new:
        return []
    before, after = _pack(old), _pack(new)
    found = _level_warnings(path, _pack_levels(before), _pack_levels(after))
    return found + _mapping_warnings(
        path,
        dict(_mapping_entries(before.get("enforcement_mappings"))),
        dict(_mapping_entries(after.get("enforcement_mappings"))),
    )
