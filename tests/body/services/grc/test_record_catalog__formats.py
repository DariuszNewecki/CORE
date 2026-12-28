"""Record formats, refusals and the traceable verdict (#1672), through the
public example plug-in and the built-in publication catalog."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from body.services.grc.record_catalog import (
    RecordInputError,
    check_record,
    judged_format,
    read_record,
    resolve_record_catalog,
)
from mind.logic.engines.registry import EngineRegistry
from mind.logic.record_contract import (
    RecordFinding,
    RecordRule,
    evaluate,
    verdict_to_dict,
)
from shared.models.audit_models import EvidenceClass
from tests.helpers.fake_plugin import engine_registry_restored, install_example_plugin


_ROOT = Path(__file__).resolve().parents[4]
_RECORDS = _ROOT / "examples" / "plugin-example" / "records"
_WORKSHOP = _ROOT / "tests" / "fixtures" / "records" / "workshop_missing_level.json"


@pytest.fixture
def example(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    """The example plug-in, installed and discovered."""
    with engine_registry_restored():
        install_example_plugin(monkeypatch, tmp_path)
        EngineRegistry._instances.clear()
        EngineRegistry._engine_classes.clear()
        EngineRegistry._engine_sources.clear()
        EngineRegistry._discovered = False
        yield


@pytest.mark.parametrize(
    ("name", "outcome"), [("order_pass", "pass"), ("order_fail", "fail")]
)
async def test_a_plugin_format_is_judged(
    example: None, name: str, outcome: str
) -> None:
    """Both records carry a ``scope`` that is not a list of ids: in this format
    it is plain content and filters nothing."""
    record = read_record(_RECORDS / f"{name}.json")
    assert record["scope"] == "warehouse north"
    verdict, rule_count = await check_record(record, "example_order_rules")
    assert (verdict.outcome, verdict.evidence_class.value) == (outcome, "proven")
    assert rule_count == 1


async def test_a_format_the_catalog_does_not_judge_is_refused(example: None) -> None:
    record = read_record(_RECORDS / "order_refused.json")
    with pytest.raises(RecordInputError, match=r"warehouse-order/2.*warehouse-order/1"):
        await check_record(record, "example_order_rules")
    known_elsewhere = read_record(_RECORDS / "order_pass.json")
    with pytest.raises(RecordInputError, match="library-snapshot/1"):
        await check_record(known_elsewhere, "publication_rules")


async def test_the_verdict_names_what_produced_it(example: None) -> None:
    record = read_record(_RECORDS / "order_pass.json")
    verdict, _ = await check_record(record, "example_order_rules")
    data = verdict_to_dict(verdict)
    catalog = resolve_record_catalog("example_order_rules")
    assert data["format"] == "record-verdict/1"
    assert data["core_version"] == importlib.metadata.version("core-runtime")
    assert data["catalog"] == {
        "id": "example_order_rules",
        "version": "0.1.0",
        "sha256": hashlib.sha256(catalog.read_bytes()).hexdigest(),
    }
    [plugin] = data["plugins"]
    assert plugin["name"] == "core-plugin-example"
    assert plugin["version"] == "0.1.0"
    assert plugin["fingerprint"].startswith("sha256:")


async def test_a_built_in_catalog_names_no_plugin(example: None) -> None:
    verdict, _ = await check_record(read_record(_WORKSHOP), "publication_rules")
    data = verdict_to_dict(verdict)
    assert data["outcome"] == "fail"
    assert data["catalog"]["id"] == "publication_rules"
    assert data["plugins"] == []


@pytest.mark.parametrize(
    "scope", ["DOC-21", {"site": "north"}, 7, True, [["DOC-21"]], [None], ""]
)
async def test_a_malformed_scope_is_refused(scope: Any) -> None:
    record = {**json.loads(_WORKSHOP.read_text(encoding="utf-8")), "scope": scope}
    with pytest.raises(RecordInputError, match="scope"):
        await check_record(record, "publication_rules")


@pytest.mark.parametrize("key", ["load_findings", "pre_findings"])
async def test_malformed_carried_findings_are_refused(key: str) -> None:
    record = {**json.loads(_WORKSHOP.read_text(encoding="utf-8")), key: {"a": 1}}
    with pytest.raises(RecordInputError, match=key):
        await check_record(record, "publication_rules")


class _OneFinding:
    engine_id = "one"
    evidence_class = EvidenceClass.PROVEN
    supports_records = True

    async def evaluate_record(self, record: Any, rule: str, params: Any) -> Any:
        from mind.logic.record_contract import engine_part

        return engine_part(self, rule, [RecordFinding(rule, "bad", True, "order-7")])


async def test_the_record_keys_count_only_when_declared() -> None:
    record = {
        "format": "x/1",
        "scope": ["order-8"],
        "pre_findings": [{"item": "order-8", "rule": "pre", "message": "m"}],
    }
    rules = [RecordRule("r", "one")]

    def lookup(_: str) -> Any:
        return _OneFinding()

    undeclared = await evaluate(record, rules, engine_lookup=lookup)
    assert undeclared.outcome == "fail"
    assert undeclared.rule_ids == ("r",)
    declared = await evaluate(
        record, rules, engine_lookup=lookup, record_keys=["scope", "pre_findings"]
    )
    assert [p.result for p in declared.parts] == ["pass", "fail"]
    assert declared.rule_ids == ("r", "pre")


def test_judged_format() -> None:
    all_keys = {"scope", "load_findings", "pre_findings"}
    assert judged_format({"catalog": {"id": "a"}}) == ("library-snapshot/1", all_keys)
    own = {"record_format": "x/1", "record_keys": ["scope"]}
    assert judged_format({"catalog": own}) == ("x/1", {"scope"})
    for bad in (
        {"record_format": None},
        {"record_format": "x/1", "record_keys": "scope"},
        {"record_format": "x/1", "record_keys": ["scoop"]},
        {"record_format": "library-snapshot/1", "record_keys": []},
    ):
        with pytest.raises(RecordInputError):
            judged_format({"catalog": bad})
