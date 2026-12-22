# src/mind/logic/engines/publication_gate/record_items.py

"""How the publication rules read a resolved record's items, and report on one."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from mind.logic.record_contract import RecordFinding


Item = Mapping[str, Any]


def _items(record: Mapping[str, Any]) -> list[tuple[str, Item]]:
    items = record.get("items") or {}
    return [(str(k), v) for k, v in sorted(items.items(), key=lambda kv: str(kv[0]))]


def _refs(item: Item, rels: Iterable[str] | None = None) -> list[Mapping[str, Any]]:
    wanted = None if rels is None else set(rels)
    return [
        ref
        for ref in item.get("refs") or ()
        if wanted is None or ref.get("rel") in wanted
    ]


def _value(item: Item) -> Mapping[str, Any]:
    value = item.get("value")
    return value if isinstance(value, Mapping) else {}


def _kind_of(params: Mapping[str, Any]) -> dict[str, str]:
    """type -> kind, from the catalog's ``kinds`` param ({kind: [types]})."""
    kinds = params.get("kinds") or {}
    return {str(t): str(kind) for kind, types in kinds.items() for t in types or ()}


def _finding(
    rule: str, item: str, message: str, blocking: bool = True
) -> RecordFinding:
    return RecordFinding(
        rule=rule, message=f"{item}: {message}", blocking=blocking, item=item
    )


def _positions(process: Item, contains_rel: str) -> list[tuple[Any, str]]:
    """A process's positions: its contains refs that carry an occurrence, in
    order, as (position id, item id)."""
    return [
        (ref.get("occurrence"), str(ref.get("to")))
        for ref in _refs(process, [contains_rel])
        if ref.get("occurrence") is not None
    ]
