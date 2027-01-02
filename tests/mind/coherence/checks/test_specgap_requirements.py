"""SPECGAP reads CORE's requirements, and never says "ok" when it could not."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import yaml

from cli.logic.coherence_coverage import check_class_coverage, coverage_lines
from mind.coherence.checker import CoherenceChecker
from mind.coherence.checks import specgap
from mind.coherence.checks.base import CheckSkipped
from mind.coherence.checks.specgap import SpecGapCheck
from shared.config import settings


REPO_ROOT = Path(__file__).resolve().parents[4]
ALL_IDS = {f"CORE-REQ-{n:03d}" for n in range(1, 19)}
MAPPING_REL = "enforcement/config/phase_responsibility.yaml"
MAPPINGS = [
    REPO_ROOT / ".intent" / MAPPING_REL,
    REPO_ROOT / "src" / "shared" / "_machinery_floor" / MAPPING_REL,
    REPO_ROOT / "examples" / "starter-intent" / ".intent" / MAPPING_REL,
]


REQUIREMENTS_REL = ".intent/requirements/CORE-REQUIREMENTS.md"
MAPPING = {"phases": {"parse": {"operationalizes_urs": ["CORE-REQ-901"]}}}


def _check(repo_root: Path = REPO_ROOT) -> SpecGapCheck:
    return SpecGapCheck(repo_root, MagicMock(action_verbs=["refuse", "stop", "block"]))


def _repo_with_mapping(tmp_path: Path, mapping: dict | None) -> Path:
    path = tmp_path / ".intent" / MAPPING_REL
    path.parent.mkdir(parents=True)
    if mapping is not None:
        path.write_text(yaml.safe_dump(mapping), encoding="utf-8")
    return tmp_path


def _write_requirements(law_parent: Path, text: str) -> None:
    path = law_parent / REQUIREMENTS_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _ids(check: SpecGapCheck) -> set[str]:
    return {ur_id for ur_id, _, _ in check._extract_ur_paragraphs()}


def test_requirements_are_law_and_have_no_copy_in_the_code() -> None:
    assert specgap._REQUIREMENTS_REL == REQUIREMENTS_REL
    assert list((REPO_ROOT / "src").rglob("CORE-REQUIREMENTS.md")) == []


def test_read_from_the_repository(tmp_path) -> None:
    _write_requirements(tmp_path, "### CORE-REQ-901: Mine\nIt must stop.\n")
    assert _ids(_check(tmp_path)) == {"CORE-REQ-901"}


def test_read_from_the_law_beside_the_code(tmp_path, monkeypatch) -> None:
    """In live the law is not in the clone; a file left in the clone is not read."""
    clone, law = tmp_path / "clone", tmp_path / "law"
    _write_requirements(clone, "### CORE-REQ-902: Stale\nIt must stop.\n")
    _write_requirements(law, "### CORE-REQ-901: Mine\nIt must stop.\n")
    monkeypatch.setattr(settings, "REPO_PATH", clone)
    monkeypatch.setattr(settings, "MIND", law / ".intent")
    assert _ids(_check(clone)) == {"CORE-REQ-901"}


def test_shipped_file_has_each_requirement_once() -> None:
    text = (REPO_ROOT / REQUIREMENTS_REL).read_text(encoding="utf-8")
    headings = Counter(re.findall(r"^### (\S+):", text, re.MULTILINE))
    assert headings == Counter(dict.fromkeys(ALL_IDS, 1))
    read = Counter(ur_id for ur_id, _, _ in _check()._extract_ur_paragraphs())
    assert read == Counter(dict.fromkeys(ALL_IDS, 1))


def test_text_after_the_last_requirement_is_not_part_of_it() -> None:
    assert not any(
        "| Old | Now |" in paragraph
        for _, _, paragraph in _check()._extract_ur_paragraphs()
    )


@pytest.mark.parametrize("path", MAPPINGS, ids=["core", "floor", "starter"])
def test_mapping_lists_every_requirement_exactly_once(path: Path) -> None:
    mapping = yaml.safe_load(path.read_text(encoding="utf-8"))
    listed = Counter(mapping["cross_cutting_urs"])
    for entry in mapping["phases"].values():
        listed.update(entry["operationalizes_urs"])
    assert listed == Counter(dict.fromkeys(ALL_IDS, 1))


async def test_shipped_requirements_and_mapping_are_checked() -> None:
    assert isinstance(await _check().run(), list)


@pytest.mark.parametrize(
    "mapping", [MAPPING, yaml.safe_load(MAPPINGS[1].read_text(encoding="utf-8"))]
)
async def test_project_without_requirements_gets_none(tmp_path, mapping) -> None:
    """Also with the floor's mapping, which names CORE's numbers."""
    check = _check(_repo_with_mapping(tmp_path, mapping))
    with pytest.raises(CheckSkipped, match=r"no requirements found: .* does not exist"):
        await check.run()


@pytest.mark.parametrize("content", ["", "# Moved\n\nSee elsewhere.\n"])
async def test_file_without_requirements_is_skipped(tmp_path, content) -> None:
    check = _check(_repo_with_mapping(tmp_path, MAPPING))
    _write_requirements(tmp_path, content)
    with pytest.raises(CheckSkipped, match=r"no requirements found: .* holds none"):
        await check.run()


@pytest.mark.parametrize(
    "mapping",
    [
        {"phases": {"parse": {"operationalizes_urs": ["CORE-REQ-999"]}}},
        {"phases": {"parse": {}}, "cross_cutting_urs": ["CORE-REQ-999"]},
    ],
    ids=["phase", "cross-cutting"],
)
async def test_unknown_number_in_mapping_is_skipped(tmp_path, mapping) -> None:
    check = _check(_repo_with_mapping(tmp_path, mapping))
    _write_requirements(tmp_path, "### CORE-REQ-901: Mine\nIt must stop.\n")
    with pytest.raises(CheckSkipped, match="unknown_requirement: CORE-REQ-999"):
        await check.run()


@pytest.mark.parametrize("mapping", [None, {}], ids=["missing", "empty"])
async def test_no_mapping_is_skipped(tmp_path, mapping) -> None:
    check = _check(_repo_with_mapping(tmp_path, mapping))
    _write_requirements(tmp_path, "### CORE-REQ-901: Mine\nIt must stop.\n")
    with pytest.raises(CheckSkipped, match="phase_responsibility_"):
        await check.run()


async def test_run_with_skipped_specgap_does_not_read_as_clean(tmp_path) -> None:
    _repo_with_mapping(tmp_path, MAPPING)
    checker = CoherenceChecker(MagicMock(), AsyncMock(), tmp_path, AsyncMock())
    others = [
        "dispatch_parity.DispatchParityCheck",
        "row3_citation.Row3CitationCheck",
        "vocabulary.VocabularyCheck",
        "path_ref.PathRefCheck",
        "intent_binding.IntentBindingCheck",
        "cross_ns_direction.CrossNsDirectionCheck",
        "sameconcern.SameConcernCheck",
    ]
    patches = [
        patch(f"mind.coherence.checks.{name}.run", AsyncMock(return_value=[]))
        for name in others
    ]
    for p in patches:
        p.start()
    try:
        status = await checker._dispatch_checks("run")
    finally:
        for p in patches:
            p.stop()

    assert status["SPECGAP"]["status"] == "skipped"
    assert status["SPECGAP"]["reason"].startswith("no requirements found")
    coverage = check_class_coverage(
        [{"domain": "_meta", "type": "check_classes_run", "check_status": status}]
    )
    assert [name for name, _ in coverage.skipped] == ["SPECGAP"]
    assert coverage.partial
    assert any("PARTIAL RUN" in line for line in coverage_lines(coverage))


def test_phases_are_read_through_the_intent_repository(tmp_path) -> None:
    phases = tmp_path / ".intent" / "phases"
    phases.mkdir(parents=True)
    (phases / "parse.yaml").write_text("failure_modes: {bad_input: refuse}\n")
    (phases / "load.yaml").write_text("phase: load\n")
    modes = _check(tmp_path)._load_phase_failure_modes()
    assert modes.pop("parse") == {"bad_input": "refuse"}
    assert modes and not any(modes.values())


def test_shipped_phases_still_give_their_failure_modes() -> None:
    law = REPO_ROOT / ".intent" / "phases"
    for phase, modes in _check()._load_phase_failure_modes().items():
        written = yaml.safe_load((law / f"{phase}.yaml").read_text(encoding="utf-8"))
        assert modes == (written.get("failure_modes") or {})
