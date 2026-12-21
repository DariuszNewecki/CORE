# src/body/governance/law_custody/law_warnings.py
"""
The D5 warnings CORE computes for a law proposal (ADR-170 D5).

Computed from the bytes alone, old against new -- no repository code runs:
- a rule added or removed (``.intent/rules/**/*.json``);
- a rule's enforcement level changed, lowering marked as weakening;
- a ``scope.excludes`` or ``governed_exclusions`` entry added, or
  ``applies_to`` narrowed (``.intent/enforcement/mappings/**/*.yaml``);
- a symbol added to the dead-code baseline (#1392: an exemption by
  another name);
- the constitutional core touched (always flagged);
- for the bundled rule packs (``src/shared/_packs/``, what adopters
  install), the same rule and scope checks, plus a changed check
  (``engine``/``params``), whose direction bytes cannot tell (#1541);
- ``CLAUDE.md`` or ``.claude/`` changed: the assistant's own contract.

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


# ID: 3f9c2b7e-6a41-4d8e-9b25-7c0e1d4a8f63
def judged(path: str) -> bool:
    """Whether compute_warnings judges *path*'s content (rules, enforcement
    mappings, the dead-code baseline), not only that it changed."""
    return (
        (path.startswith(".intent/rules/") and path.endswith(".json"))
        or (
            path.startswith(".intent/enforcement/mappings/")
            and path.endswith((".yaml", ".yml"))
        )
        or path == DEAD_CODE_BASELINE
    )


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


def _scopes(data: bytes | None) -> dict[str, tuple[set[str], set[str]]]:
    """Map rule id -> (applies_to, excludes) for an enforcement mapping.

    A ``governed_exclusions`` entry's ``file`` counts as an exclude: the
    audit honours it exactly like one (enforcement_mapping.schema.json)."""
    if data is None:
        return {}
    try:
        doc = yaml.safe_load(data)
    except (yaml.YAMLError, UnicodeDecodeError):
        return {}
    out: dict[str, tuple[set[str], set[str]]] = {}
    for rule_id, mapping in _mapping_entries(doc):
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
        out[rule_id] = (
            {str(x) for x in applies} if isinstance(applies, list) else set(),
            excluded,
        )
    return out


def _rule_warnings(path: str, old: bytes | None, new: bytes | None) -> list[LawWarning]:
    return _level_warnings(path, _rules(old), _rules(new))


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


def _scope_warnings(
    path: str, old: bytes | None, new: bytes | None
) -> list[LawWarning]:
    before, after = _scopes(old), _scopes(new)
    found: list[LawWarning] = []
    for rule_id in sorted(after):
        old_applies, old_excludes = before.get(rule_id, (set(), set()))
        new_applies, new_excludes = after[rule_id]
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
    for path in sorted(new):
        before, after = old.get(path), new[path]
        if before == after:
            continue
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
        if path.startswith(".intent/rules/") and path.endswith(".json"):
            changes.extend(_rule_warnings(path, before, after))
        if path.startswith(".intent/enforcement/mappings/") and path.endswith(
            (".yaml", ".yml")
        ):
            changes.extend(_scope_warnings(path, before, after))
        if path == DEAD_CODE_BASELINE:
            changes.extend(_baseline_warnings(path, before, after))
    return core + contract + changes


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


def _pack_checks(doc: dict[str, Any]) -> dict[str, Any]:
    """Map rule id -> (engine, params): what the check looks for."""
    return {
        rule_id: (mapping.get("engine"), mapping.get("params"))
        for rule_id, mapping in _mapping_entries(doc.get("enforcement_mappings"))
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
    found += _scope_warnings(path, old, new)
    was, now = _pack_checks(before), _pack_checks(after)
    for rule_id in sorted(was.keys() & now.keys()):
        if was[rule_id] != now[rule_id]:
            found.append(
                LawWarning(
                    "check_changed",
                    path,
                    f"{rule_id}: check changed (engine or params); "
                    "may narrow what it finds",
                    weakening=True,
                )
            )
    return found
