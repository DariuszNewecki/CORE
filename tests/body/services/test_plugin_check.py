"""ADR-177 D5, D7, D8 (#1339 PR J): checking an installed plug-in."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from body.services.plugin_check import (
    _smoke,
    check_installed_plugin,
    plugin_summaries,
)
from mind.logic.engines.registry import EngineRegistry
from shared.path_resolver import PathResolver
from tests.helpers.fake_plugin import (
    ENGINE_SOURCE,
    engine_registry_restored,
    install_example_plugin,
    install_fake_plugin,
)


_REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(autouse=True)
def _restore_registry() -> Iterator[None]:
    with engine_registry_restored():
        yield


async def test_the_example_plugin_conforms(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install_example_plugin(monkeypatch, tmp_path)
    report = await check_installed_plugin("core-plugin-example")
    assert report is not None
    assert report.problems == []
    assert report.conforms
    assert report.engines == ["example_no_todo_gate", "example_order_gate"]
    assert report.catalogs == ["example_no_todo"]
    assert report.record_catalogs == ["example_order_rules"]
    data = report.to_dict()
    assert data["format"] == "plugin-check/1"
    assert data["conforms"] is True
    assert data["fingerprint"].startswith("sha256:")


async def test_an_unknown_plugin_gives_none() -> None:
    assert await check_installed_plugin("no-such-plugin-installed") is None


async def test_a_bad_manifest_is_reported_and_not_loaded(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install_fake_plugin(
        monkeypatch,
        tmp_path,
        dist_name="j-badmanifest",
        package="j_badmanifest",
        manifest='{"format_version": 1}',
    )
    report = await check_installed_plugin("j-badmanifest")
    assert report is not None and not report.loaded and not report.conforms
    assert [p.rule for p in report.problems] == ["ADR-177 D4"]
    assert "plugin_manifest.schema.json" in report.problems[0].message


_SYNC_AND_CRASHING = """
from pathlib import Path
from typing import Any

from mind.engine_api import BaseEngine, EngineResult


class SyncGate(BaseEngine):
    engine_id = "j_sync_gate"

    def verify(self, file_path: Path, params: dict[str, Any]) -> EngineResult:
        return EngineResult(ok=True, message="ok", violations=[], engine_id=self.engine_id)


class CrashGate(BaseEngine):
    engine_id = "j_crash_gate"

    async def verify(self, file_path: Path, params: dict[str, Any]) -> EngineResult:
        raise RuntimeError("boom")
"""


async def test_engine_problems_are_reported(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install_fake_plugin(
        monkeypatch,
        tmp_path,
        dist_name="j-engines",
        package="j_engines",
        manifest=(
            '{"format_version": 1, "core_engine_api": "1", "engines": '
            '["j_engines.engines:SyncGate", "j_engines.engines:CrashGate", '
            '"j_engines.engines:Missing"]}'
        ),
        files={"engines.py": _SYNC_AND_CRASHING},
    )
    report = await check_installed_plugin("j-engines")
    assert report is not None and report.loaded and not report.conforms
    found = {(p.rule, p.subject) for p in report.problems}
    assert ("ADR-176 D7", "engines") in found  # Missing failed to import
    assert ("ADR-176 D2", "j_sync_gate") in found  # verify is not async
    assert ("ADR-177 D7", "j_crash_gate") in found  # raised on a minimal input


async def test_a_collision_with_a_builtin_is_a_problem_not_a_crash(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install_fake_plugin(
        monkeypatch,
        tmp_path,
        dist_name="j-clash",
        package="j_clash",
        manifest=(
            '{"format_version": 1, "core_engine_api": "1", '
            '"engines": ["j_clash.engines:ClashGate"]}'
        ),
        files={
            "engines.py": ENGINE_SOURCE.format(
                class_name="ClashGate", engine_id="glob_gate"
            )
        },
    )
    report = await check_installed_plugin("j-clash")
    assert report is not None
    assert any(
        p.rule == "ADR-177 D5" and "glob_gate" in p.message for p in report.problems
    )


async def test_catalog_contract_problems_are_reported(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install_fake_plugin(
        monkeypatch,
        tmp_path,
        dist_name="j-catalog",
        package="j_catalog",
        manifest='{"format_version": 1, "core_engine_api": "1", "catalogs": "catalogs"}',
        files={
            "catalogs/inventory.yaml": "format_version: 1\nframeworks: []\n",
            "catalogs/public/j_cat/catalog.yaml": (
                "format_version: 1\ncatalog: {id: j_cat}\nrequirements: []\n"
            ),
        },
    )
    report = await check_installed_plugin("j-catalog")
    assert report is not None and report.catalogs == ["j_cat"]
    assert ("ADR-174 D4", "j_cat") in {(p.rule, p.subject) for p in report.problems}


@pytest.mark.parametrize(
    "engine_id",
    sorted(
        _n
        for _n in [
            "artifact_gate",
            "ast_gate",
            "attestation_gate",
            "cli_gate",
            "contracts_gate",
            "exclusion_gate",
            "glob_gate",
            "grc_judge",
            "knowledge_gate",
            "llm_gate",
            "llm_gate_stub",
            "passive_gate",
            "publication_gate",
            "reference_gate",
            "regex_gate",
            "schema_gate",
            "taxonomy_gate",
            "workflow_gate",
        ]
    ),
)
async def test_every_builtin_engine_passes_the_run_check(engine_id: str) -> None:
    EngineRegistry.initialize(PathResolver.from_repo(_REPO_ROOT))
    sample = _REPO_ROOT / "README.md"
    assert (
        await _smoke(EngineRegistry._engine_classes[engine_id], engine_id, sample) == []
    )


def test_plugin_summaries_name_version_and_fingerprint(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install_example_plugin(monkeypatch, tmp_path)
    (row,) = [r for r in plugin_summaries() if r["name"] == "core-plugin-example"]
    assert row["version"] == "0.1.0"
    assert row["fingerprint"].startswith("sha256:")


RECORD_ENGINE = """
from pathlib import Path

from mind.engine_api import BaseEngine, EngineResult, EvidenceClass, RulePart


class RecordGate(BaseEngine):
    engine_id = "{engine_id}"
    evidence_class = EvidenceClass.PROVEN
    supports_records = True

    @classmethod
    def record_catalogs(cls):
        return {hook}

    async def verify(self, file_path, params):
        return EngineResult(ok=True, message="", violations=[], engine_id=self.engine_id)

    async def evaluate_record(self, record, rule, params):
        return RulePart(rule, self.engine_id, self.evidence_class, "pass")
"""

RECORD_CATALOG = """
format_version: 1
catalog:
  id: {catalog_id}
  {extra}
requirements:
  - id: r.one
    engine: rec_gate
"""


def _install_record_plugin(monkeypatch, site: Path, hook: str, catalog: str) -> None:
    install_fake_plugin(
        monkeypatch,
        site,
        dist_name="rec-plugin",
        package="rec_plugin",
        manifest='{"format_version": 1, "core_engine_api": "1", '
        '"engines": ["rec_plugin.engines:RecordGate"]}',
        files={
            "engines.py": RECORD_ENGINE.format(engine_id="rec_gate", hook=hook),
            "rules/catalog.yaml": catalog,
            "rules/provenance.yaml": "format_version: 1\nframework: x\n",
        },
    )


_HOOK = '{"my_rules": Path(__file__).parent / "rules" / "catalog.yaml"}'


@pytest.mark.parametrize(
    ("hook", "catalog_id", "extra", "rule", "words"),
    [
        ("['my_rules']", "my_rules", "title: x", "ADR-177 D7", "does not give"),
        (
            '{"my_rules": Path("/no/such/catalog.yaml")}',
            "my_rules",
            "title: x",
            "ADR-177 D7",
            "has no file",
        ),
        (_HOOK, "other_id", "title: x", "ADR-177 D7", "'other_id'"),
        (_HOOK, "my_rules", "record_format: 7", "ADR-173 D7", "record_format"),
        (
            _HOOK,
            "my_rules",
            'record_format: "a/1"\n  record_keys: [scoop]',
            "ADR-173 D7",
            "record_keys",
        ),
    ],
)
async def test_a_bad_record_catalog_is_reported(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    hook: str,
    catalog_id: str,
    extra: str,
    rule: str,
    words: str,
) -> None:
    _install_record_plugin(
        monkeypatch,
        tmp_path,
        hook,
        RECORD_CATALOG.format(catalog_id=catalog_id, extra=extra),
    )
    report = await check_installed_plugin("rec-plugin")
    assert report is not None
    assert not report.conforms
    assert [p for p in report.problems if p.rule == rule and words in p.message]


async def test_a_record_catalog_id_of_core_is_a_collision(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _install_record_plugin(
        monkeypatch,
        tmp_path,
        _HOOK.replace("my_rules", "publication_rules"),
        RECORD_CATALOG.format(catalog_id="publication_rules", extra="title: x"),
    )
    report = await check_installed_plugin("rec-plugin")
    assert report is not None
    clash = [p.message for p in report.problems if p.rule == "ADR-177 D5"]
    assert len(clash) == 1
    assert "publication_gate (built-in)" in clash[0]
    assert "rec_gate (plug-in rec-plugin 0.1.0)" in clash[0]
