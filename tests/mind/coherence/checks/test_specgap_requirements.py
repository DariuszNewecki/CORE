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


REPO_ROOT = Path(__file__).resolve().parents[4]
ALL_IDS = {f"CORE-REQ-{n:03d}" for n in range(1, 19)}
MAPPING_REL = "enforcement/config/phase_responsibility.yaml"
MAPPINGS = [
    REPO_ROOT / ".intent" / MAPPING_REL,
    REPO_ROOT / "src" / "shared" / "_machinery_floor" / MAPPING_REL,
    REPO_ROOT / "examples" / "starter-intent" / ".intent" / MAPPING_REL,
]


def _check(repo_root: Path = REPO_ROOT) -> SpecGapCheck:
    return SpecGapCheck(repo_root, MagicMock(action_verbs=["refuse", "stop", "block"]))


def _repo_with_mapping(tmp_path: Path, mapping: dict | None) -> Path:
    path = tmp_path / ".intent" / MAPPING_REL
    path.parent.mkdir(parents=True)
    if mapping is not None:
        path.write_text(yaml.safe_dump(mapping), encoding="utf-8")
    return tmp_path


def test_shipped_file_has_each_requirement_once() -> None:
    text = specgap._REQUIREMENTS_PATH.read_text(encoding="utf-8")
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


async def test_missing_requirements_file_is_skipped(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(specgap, "_REQUIREMENTS_PATH", tmp_path / "gone.md")
    with pytest.raises(CheckSkipped, match="requirements_file_missing"):
        await _check().run()


@pytest.mark.parametrize("content", ["", "# Moved\n\nSee elsewhere.\n"])
async def test_file_without_requirements_is_skipped(
    tmp_path, monkeypatch, content
) -> None:
    path = tmp_path / "empty.md"
    path.write_text(content, encoding="utf-8")
    monkeypatch.setattr(specgap, "_REQUIREMENTS_PATH", path)
    with pytest.raises(CheckSkipped, match="requirements_file_has_no_requirements"):
        await _check().run()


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
    with pytest.raises(CheckSkipped, match="unknown_requirement: CORE-REQ-999"):
        await check.run()


@pytest.mark.parametrize("mapping", [None, {}], ids=["missing", "empty"])
async def test_no_mapping_is_skipped(tmp_path, mapping) -> None:
    check = _check(_repo_with_mapping(tmp_path, mapping))
    with pytest.raises(CheckSkipped, match="phase_responsibility_"):
        await check.run()


async def test_run_with_skipped_specgap_does_not_read_as_clean(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(specgap, "_REQUIREMENTS_PATH", tmp_path / "gone.md")
    checker = CoherenceChecker(MagicMock(), AsyncMock(), REPO_ROOT, AsyncMock())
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
    assert status["SPECGAP"]["reason"] == "requirements_file_missing"
    coverage = check_class_coverage(
        [{"domain": "_meta", "type": "check_classes_run", "check_status": status}]
    )
    assert [name for name, _ in coverage.skipped] == ["SPECGAP"]
    assert coverage.partial
    assert any("PARTIAL RUN" in line for line in coverage_lines(coverage))
