# src/mind/logic/engines/publication_gate/rules.py

"""
The 10 publication rules (ADR-173 D14), as pure functions over a resolved
record (format ``library-snapshot/1``).

Each rule takes the record, the rule id and the rule's params from the
catalog, and returns findings; the evaluator turns them into pass / fail /
undecided (D13). Item kinds, type names and relation names come from params,
never from code. A ref whose target is not in the snapshot is reported only by
``reference``; every other rule skips it.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from typing import Any

from mind.logic.record_contract import RecordFinding

from .record_items import _finding, _items, _kind_of, _positions, _refs, _value
from .structure import authority, composition


RuleFn = Callable[[Mapping[str, Any], str, Mapping[str, Any]], list[RecordFinding]]


# ---------------------------------------------------------------------------
# 1. reference
# ---------------------------------------------------------------------------


# ID: 936dacf9-3162-4c3f-9c2a-f0d5533c3c9f
def reference(
    record: Mapping[str, Any], rule: str, params: Mapping[str, Any]
) -> list[RecordFinding]:
    """Every ref points to an item in the snapshot."""
    items = record.get("items") or {}
    known = {str(k) for k in record.get("known") or ()}
    findings = []
    for item_id, item in _items(record):
        for ref in _refs(item):
            target = str(ref.get("to"))
            if target in items:
                continue
            why = (
                "id exists but has no usable version on that date"
                if target in known
                else "no such id"
            )
            findings.append(
                _finding(rule, item_id, f"{ref.get('rel')} ref to {target}: {why}")
            )
    return findings


# ---------------------------------------------------------------------------
# 2. role
# ---------------------------------------------------------------------------


# ID: 03377665-49b7-4f79-9142-a082ec1d39e9
def role(
    record: Mapping[str, Any], rule: str, params: Mapping[str, Any]
) -> list[RecordFinding]:
    """Every owner, and every ref with a role relation, points to a role."""
    items = record.get("items") or {}
    role_type = params.get("role_type", "role")
    rels = params.get("role_rels", ["role", "editor", "holder", "delegate"])
    findings = []
    for item_id, item in _items(record):
        owner = item.get("owner")
        if owner in items and items[owner].get("type") != role_type:
            findings.append(
                _finding(
                    rule,
                    item_id,
                    f"owner {owner} is a {items[owner].get('type')}, not a {role_type}",
                )
            )
        for ref in _refs(item, rels):
            target = ref.get("to")
            if target in items and items[target].get("type") != role_type:
                findings.append(
                    _finding(
                        rule,
                        item_id,
                        f"{ref.get('rel')} ref to {target} is a "
                        f"{items[target].get('type')}, not a {role_type}",
                    )
                )
    return findings


# ---------------------------------------------------------------------------
# 4. trace
# ---------------------------------------------------------------------------


# ID: 56066668-add2-46a5-928a-faa5606ec8e4
def trace(
    record: Mapping[str, Any], rule: str, params: Mapping[str, Any]
) -> list[RecordFinding]:
    """implements runs control -> requirement -> commitment; addresses -> clause."""
    items = record.get("items") or {}
    implements_rel = params.get("implements_rel", "implements")
    addresses_rel = params.get("addresses_rel", "addresses")
    may_implement = {
        str(k): str(v) for k, v in (params.get("implements") or {}).items()
    }
    clause_type = params.get("clause_type", "clause")
    needs_one = set(params.get("must_implement", ["requirement"]))
    findings = []
    for item_id, item in _items(record):
        item_type = str(item.get("type"))
        refs = _refs(item, [implements_rel])
        allowed = may_implement.get(item_type)
        if refs and allowed is None:
            findings.append(
                _finding(
                    rule, item_id, f"a {item_type} may not {implements_rel} anything"
                )
            )
        good = missing = 0
        for ref in refs:
            target = ref.get("to")
            if target not in items:
                missing += 1
                continue
            if allowed is not None and items[target].get("type") != allowed:
                findings.append(
                    _finding(
                        rule,
                        item_id,
                        f"{implements_rel} ref to {target} is a "
                        f"{items[target].get('type')}, not a {allowed}",
                    )
                )
            elif allowed is not None:
                good += 1
        if item_type in needs_one and good == 0 and missing == 0:
            findings.append(
                _finding(
                    rule,
                    item_id,
                    f"a {item_type} must {implements_rel} at least one {allowed}",
                )
            )
        for ref in _refs(item, [addresses_rel]):
            target = ref.get("to")
            if target in items and items[target].get("type") != clause_type:
                findings.append(
                    _finding(
                        rule,
                        item_id,
                        f"{addresses_rel} ref to {target} is a "
                        f"{items[target].get('type')}, not a {clause_type}",
                    )
                )
    return findings


# ---------------------------------------------------------------------------
# 5. cross_reference
# ---------------------------------------------------------------------------


# ID: 1bdc706b-2a06-4eb0-bfd2-e84c39b605a7
def cross_reference(
    record: Mapping[str, Any], rule: str, params: Mapping[str, Any]
) -> list[RecordFinding]:
    """A cites ref never points to a document."""
    items = record.get("items") or {}
    kind_of = _kind_of(params)
    cites_rel = params.get("cites_rel", "cites")
    findings = []
    for item_id, item in _items(record):
        for ref in _refs(item, [cites_rel]):
            target = ref.get("to")
            if (
                target in items
                and kind_of.get(str(items[target].get("type"))) == "document"
            ):
                findings.append(
                    _finding(
                        rule,
                        item_id,
                        f"{cites_rel} ref to {target} points to a document; "
                        "cite the model behind it",
                    )
                )
    return findings


# ---------------------------------------------------------------------------
# 6. flow
# ---------------------------------------------------------------------------


# ID: b0c034fa-5ef5-4ebb-919b-d7fa42c01868
def flow(
    record: Mapping[str, Any], rule: str, params: Mapping[str, Any]
) -> list[RecordFinding]:
    """The flow links inside each process are well formed."""
    items = record.get("items") or {}
    contains_rel = params.get("contains_rel", "contains")
    process_types = set(params.get("process_types", ["process"]))
    decision_type = params.get("decision_type", "decision")
    branch, loop = params.get("branch_kind", "branch"), params.get("loop_kind", "loop")
    findings = []
    for item_id, process in _items(record):
        if process.get("type") not in process_types:
            continue
        positions = _positions(process, contains_rel)
        index = {pos: i for i, (pos, _) in enumerate(positions)}
        at = dict(positions)
        links = [
            link
            for link in _value(process).get("flow") or ()
            if isinstance(link, Mapping)
        ]
        incoming: set[Any] = set()
        outcome_links: dict[Any, list[Any]] = {}

        def _bad(message: str, _item_id: str = item_id) -> None:
            findings.append(_finding(rule, _item_id, message))

        for n, link in enumerate(links, start=1):
            src, dst = link.get("from"), link.get("to")
            kind, outcome = link.get("kind"), link.get("outcome")
            label = f"flow link {n} ({src} -> {dst})"
            if src not in index or dst not in index:
                _bad(f"{label}: both ends must be positions in the process")
                continue
            incoming.add(dst)
            source = items.get(at[src])
            if source is not None and source.get("type") == decision_type:
                if kind not in (branch, loop):
                    _bad(
                        f"{label}: a link leaving a decision is a {branch} or a {loop}"
                    )
                outcomes = list(_value(source).get("outcomes") or ())
                if outcome not in outcomes:
                    _bad(
                        f"{label}: outcome {outcome!r} is not one of {at[src]}'s outcomes"
                    )
                else:
                    outcome_links.setdefault(src, []).append(outcome)
            elif source is not None and (kind == branch or outcome is not None):
                _bad(f"{label}: only decisions branch or carry an outcome")
            if kind == loop:
                if index[dst] > index[src]:
                    _bad(f"{label}: a {loop} never points forward")
            elif index[dst] <= index[src]:
                _bad(f"{label}: a non-{loop} link never points backward or to itself")
        for pos, target in positions:
            source = items.get(target)
            if source is None or source.get("type") != decision_type:
                continue
            given = outcome_links.get(pos, [])
            for outcome in _value(source).get("outcomes") or ():
                count = given.count(outcome)
                if count != 1:
                    _bad(
                        f"decision at {pos}: outcome {outcome!r} has {count} links, needs exactly one"
                    )
        for pos, _ in positions[1:]:
            if pos not in incoming:
                _bad(f"position {pos} has no incoming link")
    return findings


# ---------------------------------------------------------------------------
# 7. occurrence
# ---------------------------------------------------------------------------


# ID: 55b2aeb9-044b-439c-a617-1a7098c3b6c6
def occurrence(
    record: Mapping[str, Any], rule: str, params: Mapping[str, Any]
) -> list[RecordFinding]:
    """Position ids are unique; each raci item has an occurrence link, and it
    points to an existing step position. CORE checks the link's presence
    itself rather than relying on the caller's schema check."""
    items = record.get("items") or {}
    contains_rel = params.get("contains_rel", "contains")
    process_types = set(params.get("process_types", ["process"]))
    raci_type = params.get("raci_type", "raci")
    occurrence_rel = params.get("occurrence_rel", "occurrence")
    step_type = params.get("step_type", "step")
    findings = []
    for item_id, item in _items(record):
        if item.get("type") in process_types:
            seen: set[Any] = set()
            for pos, _ in _positions(item, contains_rel):
                if pos in seen:
                    findings.append(
                        _finding(rule, item_id, f"position id {pos!r} is used twice")
                    )
                seen.add(pos)
        if item.get("type") != raci_type:
            continue
        if not _refs(item, [occurrence_rel]):
            findings.append(
                _finding(rule, item_id, f"raci item has no {occurrence_rel} link")
            )
        for ref in _refs(item, [occurrence_rel]):
            target = ref.get("to")
            if target not in items:
                continue
            process = items[target]
            if process.get("type") not in process_types:
                findings.append(
                    _finding(
                        rule,
                        item_id,
                        f"{occurrence_rel} ref to {target} is not a process",
                    )
                )
                continue
            at = dict(_positions(process, contains_rel))
            pos = ref.get("occurrence")
            if pos not in at:
                findings.append(
                    _finding(rule, item_id, f"{target} has no position {pos!r}")
                )
                continue
            holder = items.get(at[pos])
            if holder is not None and holder.get("type") != step_type:
                findings.append(
                    _finding(
                        rule,
                        item_id,
                        f"position {pos!r} in {target} holds a {holder.get('type')}, "
                        f"not a {step_type}",
                    )
                )
    return findings


# ---------------------------------------------------------------------------
# 8. raci
# ---------------------------------------------------------------------------


def _letters(assignment: Any) -> list[str]:
    if isinstance(assignment, str):
        return [ch.upper() for ch in assignment if ch.isalpha()]
    if isinstance(assignment, list | tuple):
        return [str(a).strip().upper() for a in assignment]
    return []


# ID: 597f8bb2-c786-4076-b935-8718a99a2218
def raci(
    record: Mapping[str, Any], rule: str, params: Mapping[str, Any]
) -> list[RecordFinding]:
    """Each step position has exactly one A and at least one R."""
    items = record.get("items") or {}
    contains_rel = params.get("contains_rel", "contains")
    process_types = set(params.get("process_types", ["process"]))
    raci_type = params.get("raci_type", "raci")
    occurrence_rel = params.get("occurrence_rel", "occurrence")
    step_type = params.get("step_type", "step")
    letters: dict[tuple[str, Any], list[str]] = {}
    for _, item in _items(record):
        if item.get("type") != raci_type:
            continue
        for ref in _refs(item, [occurrence_rel]):
            key = (str(ref.get("to")), ref.get("occurrence"))
            letters.setdefault(key, []).extend(_letters(_value(item).get("assignment")))
    findings = []
    for item_id, process in _items(record):
        if process.get("type") not in process_types:
            continue
        for pos, target in _positions(process, contains_rel):
            holder = items.get(target)
            if holder is None or holder.get("type") != step_type:
                continue
            given = letters.get((item_id, pos), [])
            a, r = given.count("A"), given.count("R")
            if a != 1 or r < 1:
                findings.append(
                    _finding(
                        rule,
                        item_id,
                        f"step at {pos!r} needs exactly one A and at least one R, "
                        f"has {a} A and {r} R",
                    )
                )
    return findings


# ---------------------------------------------------------------------------
# 9. dressing
# ---------------------------------------------------------------------------


_DRESSING_WORDS = [
    "must", "shall", "require", "requires", "required", "requiring",
    "except", "excepted", "unless",
]  # fmt: skip


# ID: a9079187-c402-402f-98f4-eb138482b88b
def dressing(
    record: Mapping[str, Any], rule: str, params: Mapping[str, Any]
) -> list[RecordFinding]:
    """A document's dressing paragraphs use no normative words."""
    kind_of = _kind_of(params)
    words = params.get("words", _DRESSING_WORDS)
    pattern = re.compile(
        r"\b(" + "|".join(map(re.escape, words)) + r")\b", re.IGNORECASE
    )
    findings = []
    for item_id, item in _items(record):
        if kind_of.get(str(item.get("type"))) != "document":
            continue
        for n, paragraph in enumerate(_value(item).get("dressing") or (), start=1):
            if not isinstance(paragraph, str):
                continue
            found = sorted({m.group(1).lower() for m in pattern.finditer(paragraph)})
            if found:
                findings.append(
                    _finding(
                        rule,
                        item_id,
                        f"dressing paragraph {n} uses normative word(s): {', '.join(found)}",
                    )
                )
    return findings


RULES: dict[str, RuleFn] = {
    "reference": reference,
    "role": role,
    "composition": composition,
    "trace": trace,
    "cross_reference": cross_reference,
    "flow": flow,
    "occurrence": occurrence,
    "raci": raci,
    "dressing": dressing,
    "authority": authority,
}
