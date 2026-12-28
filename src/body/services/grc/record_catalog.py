# src/body/services/grc/record_catalog.py

"""Load a record catalog: a catalog whose rules judge records (ADR-173 D9).

Same file format and the same ADR-174 checks as any catalog (``check_catalog``:
format schemas, provenance beside it, known engine ids), read from a path
rather than resolved under the GRC catalog root: a record catalog lives with the
engine module that runs it (D15) and has no inventory entry. Warn mode as in
ADR-174: warnings are logged and the catalog still loads.

Each requirement becomes a ``RecordRule``. ``enforcement: reporting`` makes a
rule non-blocking; anything else, or nothing, keeps it blocking (D13).

A catalog says which record format it judges (``catalog.record_format``; without
it, ``library-snapshot/1``). A record in any other format is refused, never
judged. In a format of its own, a catalog lists under ``catalog.record_keys``
which of ``scope``, ``load_findings`` and ``pre_findings`` have the ADR-173
meaning; the others are plain record content.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import yaml

from body.services.grc.catalog_contract import (
    CatalogContractWarning,
    check_catalog,
    log_warnings,
)
from mind.logic.record_contract import (
    LIBRARY_SNAPSHOT,
    RECORD_KEYS,
    RecordRule,
    RecordVerdict,
    VerdictBasis,
    evaluate,
    plugins_used,
    record_catalogs,
)


# ID: 4a54db74-c609-492c-af22-f9d15f72dc7e
class RecordInputError(ValueError):
    """The record file or the catalog id cannot be used; nothing was judged."""


# ID: 6a1d4c2e-8b3f-4e7a-9c5d-2f0b8e1a7d34
def record_catalog_warnings(path: Path) -> list[CatalogContractWarning]:
    """The ADR-174 contract warnings for the record catalog at ``path``."""
    return check_catalog(path)


@dataclass(frozen=True)
# ID: 62ceaccf-a54e-478f-b13f-e47994dfa920
class RecordCatalog:
    """A loaded record catalog: its rules in catalog order, the record format
    it judges and what identifies this exact file."""

    rules: tuple[RecordRule, ...]
    record_format: str
    record_keys: frozenset[str]
    version: str | None
    sha256: str


# ID: 3e9b7f1a-5c2d-4a8e-b6f0-9d1c4e7a2b58
def load_record_catalog(path: Path) -> RecordCatalog:
    """The record catalog at ``path``. The file's bytes are read once, so the
    hash names exactly the rules returned."""
    log_warnings(record_catalog_warnings(path))
    raw = path.read_bytes()
    data = yaml.safe_load(raw) or {}
    record_format, record_keys = judged_format(data)
    version = (data.get("catalog") or {}).get("catalog_version")
    return RecordCatalog(
        rules=tuple(_rule(entry) for entry in data.get("requirements") or []),
        record_format=record_format,
        record_keys=record_keys,
        version=None if version is None else str(version),
        sha256=hashlib.sha256(raw).hexdigest(),
    )


# ID: e1246d3b-02d0-4328-8778-cce60b62aaaa
def judged_format(data: Mapping[str, Any]) -> tuple[str, frozenset[str]]:
    """The record format a catalog judges, and the record keys that have the
    ADR-173 meaning in it. Raises ``RecordInputError`` when either is
    declared wrongly."""
    meta = data.get("catalog") or {}
    record_format = meta.get("record_format", LIBRARY_SNAPSHOT)
    if not isinstance(record_format, str) or not record_format.strip():
        raise RecordInputError(
            f"catalog.record_format must be a format name, got {record_format!r}"
        )
    keys = meta.get("record_keys")
    if record_format == LIBRARY_SNAPSHOT:
        if keys is not None:
            raise RecordInputError(
                f"catalog.record_keys cannot be set for {LIBRARY_SNAPSHOT!r}: "
                "CORE defines that format"
            )
        return record_format, RECORD_KEYS
    if keys is None:
        return record_format, frozenset()
    if not isinstance(keys, list) or not all(
        isinstance(key, str) and key in RECORD_KEYS for key in keys
    ):
        raise RecordInputError(
            f"catalog.record_keys must be a list from {sorted(RECORD_KEYS)}, "
            f"got {keys!r}"
        )
    return record_format, frozenset(keys)


def _rule(entry: dict[str, Any]) -> RecordRule:
    return RecordRule(
        rule_id=str(entry["id"]),
        engine=str(entry["engine"]),
        params=dict(entry.get("params") or {}),
        blocking=entry.get("enforcement") != "reporting",
    )


# ID: 7c7e52e3-53a5-4bb6-ac72-87296eb55f12
def resolve_record_catalog(catalog_id: str) -> Path:
    """The path of a record catalog by its id, as the engines that ship
    one declare it (ADR-173 D15)."""
    catalogs = record_catalogs()
    path = catalogs.get(catalog_id)
    if path is None:
        known = ", ".join(sorted(catalogs)) or "none"
        raise RecordInputError(
            f"unknown record catalog {catalog_id!r} (known: {known})"
        )
    if not Path(path).is_file():
        raise RecordInputError(f"record catalog {catalog_id!r} has no file at {path}")
    return Path(path)


# ID: 4ca7e7e1-703c-46bb-9265-ac170a829f97
def read_record(path: Path) -> dict[str, Any]:
    """A record file: a JSON object that names its ``format``. Anything else
    raises ``RecordInputError``. Whether the format can be judged depends on
    the catalog (``check_record``)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RecordInputError(f"cannot read record {path}: {exc}") from exc
    if not isinstance(data, Mapping):
        raise RecordInputError(f"record {path} is not a JSON object")
    if not isinstance(data.get("format"), str):
        raise RecordInputError(f"record {path} does not name its format")
    return dict(data)


# ID: e3751a53-6e09-437d-9a82-d5370cea9121
async def check_record(
    record: Mapping[str, Any], catalog_id: str
) -> tuple[RecordVerdict, int]:
    """Judge ``record`` against the record catalog ``catalog_id`` (ADR-173).
    Returns the verdict, with what produced it, and the number of rules.
    A record in a format the catalog does not judge, or with a malformed
    scope, raises ``RecordInputError``. Stores nothing."""
    catalog = load_record_catalog(resolve_record_catalog(catalog_id))
    if record.get("format") != catalog.record_format:
        raise RecordInputError(
            f"the record has format {record.get('format')!r}; catalog "
            f"{catalog_id!r} judges {catalog.record_format!r}"
        )
    if catalog.record_format == LIBRARY_SNAPSHOT and not isinstance(
        record.get("items"), Mapping
    ):
        raise RecordInputError("the record has no items object")
    try:
        verdict = await evaluate(record, catalog.rules, record_keys=catalog.record_keys)
    except ValueError as exc:
        raise RecordInputError(str(exc)) from exc
    engine_ids = {rule.engine for rule in catalog.rules}
    basis = VerdictBasis(
        core_version=importlib.metadata.version("core-runtime"),
        catalog_id=catalog_id,
        catalog_version=catalog.version,
        catalog_sha256=catalog.sha256,
        plugins=tuple(plugins_used(catalog_id, engine_ids)),
    )
    return replace(verdict, basis=basis), len(catalog.rules)
