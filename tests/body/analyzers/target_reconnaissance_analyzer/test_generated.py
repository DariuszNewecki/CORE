from __future__ import annotations

from body.analyzers.target_reconnaissance_analyzer import UnavailableTopic


# ID: 34d666c4-1eae-44eb-b0ef-0e1536325f69
def test_UnavailableTopic():
    topic = UnavailableTopic(topic="tests", reason="no test framework detected")

    assert topic.topic == "tests"
    assert topic.reason == "no test framework detected"

    payload = topic.as_dict()
    assert payload == {"topic": "tests", "reason": "no test framework detected"}
    assert isinstance(payload, dict)
    assert set(payload.keys()) == {"topic", "reason"}

    # Mutating the returned dict must not affect the instance
    payload["topic"] = "mutated"
    assert topic.as_dict() == {"topic": "tests", "reason": "no test framework detected"}

    # Empty strings are preserved, not coerced
    empty = UnavailableTopic(topic="", reason="")
    assert empty.as_dict() == {"topic": "", "reason": ""}

    # Positional construction works in dataclass field order
    positional = UnavailableTopic("coverage", "tool unavailable")
    assert positional.topic == "coverage"
    assert positional.reason == "tool unavailable"
    assert positional.as_dict() == {"topic": "coverage", "reason": "tool unavailable"}


# ID: dccd0ed3-6ce7-4faa-861b-18579322df8b
def test_UnavailableTopic_as_dict():
    from body.analyzers.target_reconnaissance_analyzer import UnavailableTopic

    topic = UnavailableTopic(topic="deployment", reason="no target files found")

    result = topic.as_dict()

    assert result == {"topic": "deployment", "reason": "no target files found"}
    assert type(result) is dict
    assert set(result.keys()) == {"topic", "reason"}

    # A second, distinct instance must produce its own values (no shared state)
    other = UnavailableTopic(topic="testing", reason="coverage below threshold")
    assert other.as_dict() == {"topic": "testing", "reason": "coverage below threshold"}
    assert topic.as_dict() == {"topic": "deployment", "reason": "no target files found"}

    # Mutating the returned dict must not affect the instance
    returned = topic.as_dict()
    returned["topic"] = "mutated"
    assert topic.as_dict()["topic"] == "deployment"


import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from body.analyzers.target_reconnaissance_analyzer import TargetReconnaissanceAnalyzer


# ID: 66e60b66-fb34-41f0-816b-020d896d6b7e
def test_TargetReconnaissanceAnalyzer(tmp_path: Path):
    import hashlib

    repo_root = tmp_path / "target"
    repo_root.mkdir()
    (repo_root / "README.md").write_text("hello", encoding="utf-8")
    (repo_root / "main.py").write_text("print('x')", encoding="utf-8")
    (repo_root / "notes.txt").write_text("notes", encoding="utf-8")

    src_dir = repo_root / "src"
    src_dir.mkdir()
    (src_dir / "app.py").write_text("x = 1", encoding="utf-8")

    nested_dir = repo_root / "src" / "pkg"
    nested_dir.mkdir()
    (nested_dir / "mod.py").write_text("y = 2", encoding="utf-8")

    skipped_dir = repo_root / "__pycache__"
    skipped_dir.mkdir()
    (skipped_dir / "junk.pyc").write_text("junk", encoding="utf-8")

    # ID: 1aad06de-e020-41b7-bb34-e30ba3baab08
    def make_ref(ref_id: str, globs: list[str]):
        return SimpleNamespace(id=ref_id, content={"discovery": globs})

    repository = MagicMock()
    repository.list_artifact_types.return_value = [
        make_ref("python", ["**/*.py"]),
        make_ref("markdown", ["**/*.md"]),
        make_ref("empty_globs", []),
        make_ref("missing_type", ["**/*.rs"]),
    ]

    analyzer = TargetReconnaissanceAnalyzer(intent_repository=repository)

    result = asyncio.run(analyzer.execute(repo_root))

    repository.initialize.assert_called_once()
    repository.list_artifact_types.assert_called_once()

    assert result.ok is True
    assert result.component_id == "target_reconnaissance_analyzer"
    assert result.confidence == 1.0

    data = result.data
    raw = data["recon_raw"]

    # 5 readable files: README.md, main.py, notes.txt, src/app.py, src/pkg/mod.py
    assert raw["file_count"] == 5
    assert raw["layout"] == {
        ".": 3,
        "src": 1,
        "src/pkg": 1,
    }
    assert raw["artifact_types_present"] == {"markdown": 1, "python": 3}
    assert raw["artifact_type_examples"] == {
        "markdown": ["README.md"],
        "python": ["main.py", "src/app.py", "src/pkg/mod.py"],
    }
    assert raw["unclassified_count"] == 1
    assert raw["unclassified_suffixes"] == {".txt": 1}

    unavailable = data["unavailable"]
    topics = {item["topic"]: item["reason"] for item in unavailable}
    assert len(unavailable) == 2
    assert "artifact_type:empty_globs" in topics
    assert "no discovery globs" in topics["artifact_type:empty_globs"]
    assert "artifact_type:missing_type" in topics
    assert "no file in the target matches" in topics["artifact_type:missing_type"]
    assert "artifact_type:python" not in topics
    assert "artifact_type:markdown" not in topics

    expected_text = data["recon_text"]
    assert expected_text.startswith("TARGET RECONNAISSANCE")
    assert "Files observed: 5" in expected_text
    assert "python: 3 (main.py, src/app.py, src/pkg/mod.py)" in expected_text
    assert "markdown: 1 (README.md)" in expected_text
    assert "Unclassified files: 1" in expected_text
    assert ".txt: 1" in expected_text
    assert (
        data["recon_digest"]
        == hashlib.sha256(expected_text.encode("utf-8")).hexdigest()
    )
    assert len(data["recon_digest"]) == 64

    # Non-directory target -> refusal, not error
    not_dir = tmp_path / "not_a_dir.txt"
    not_dir.write_text("x", encoding="utf-8")
    refusal = asyncio.run(analyzer.execute(not_dir))
    assert refusal.ok is False
    assert refusal.component_id == "target_reconnaissance_analyzer"
    assert "not one" in refusal.reason
    assert refusal.original_request == str(not_dir)

    # Registry failure -> unavailable topic, still ok
    broken_repository = MagicMock()
    broken_repository.initialize.side_effect = RuntimeError("boom")
    broken_analyzer = TargetReconnaissanceAnalyzer(intent_repository=broken_repository)
    broken_result = asyncio.run(broken_analyzer.execute(repo_root))
    assert broken_result.ok is True
    broken_topics = {
        item["topic"]: item["reason"] for item in broken_result.data["unavailable"]
    }
    assert "artifact_type_registry" in broken_topics
    assert "boom" in broken_topics["artifact_type_registry"]
    assert broken_result.data["recon_raw"]["artifact_types_present"] == {}
    assert broken_result.data["recon_raw"]["unclassified_count"] == 5
    assert broken_result.data["recon_raw"]["unclassified_suffixes"] == {
        ".md": 1,
        ".py": 3,
        ".txt": 1,
    }
    assert (
        "(none -- no file matched any registered type)"
        in broken_result.data["recon_text"]
    )

    # Empty target -> unavailable contents topic
    empty_root = tmp_path / "empty"
    empty_root.mkdir()
    empty_analyzer = TargetReconnaissanceAnalyzer(intent_repository=repository)
    empty_result = asyncio.run(empty_analyzer.execute(empty_root))
    assert empty_result.ok is True
    empty_topics = {
        item["topic"]: item["reason"] for item in empty_result.data["unavailable"]
    }
    assert "contents" in empty_topics
    assert "no readable files" in empty_topics["contents"]
    assert empty_result.data["recon_raw"]["file_count"] == 0
    assert empty_result.data["recon_raw"]["layout"] == {}
    assert empty_result.data["recon_raw"]["artifact_types_present"] == {}
    assert "(none)" in empty_result.data["recon_text"]
    assert (
        "(none -- no file matched any registered type)"
        in empty_result.data["recon_text"]
    )


import hashlib
from unittest.mock import patch

from shared.models.refusal_result import RefusalResult


# ID: 8055af89-bfb6-469d-bbe1-00a98dfe09c8
def test_TargetReconnaissanceAnalyzer_execute(tmp_path):
    analyzer = TargetReconnaissanceAnalyzer()
    analyzer.component_id = "target_reconnaissance_analyzer"
    real_phase = analyzer.phase

    # --- Failure / early return path: target is not a readable directory ---
    missing = tmp_path / "does_not_exist"
    refusal = asyncio.run(analyzer.execute(missing))
    assert isinstance(refusal, RefusalResult)
    assert refusal.ok is False
    assert refusal.component_id == "target_reconnaissance_analyzer"
    assert "not one." in refusal.reason
    assert str(missing.resolve()) in refusal.reason
    assert refusal.original_request == str(missing)

    # A file (not a directory) must also be refused.
    a_file = tmp_path / "afile.txt"
    a_file.write_text("hello", encoding="utf-8")
    refusal_file = asyncio.run(analyzer.execute(a_file))
    assert isinstance(refusal_file, RefusalResult)
    assert refusal_file.ok is False
    assert str(a_file.resolve()) in refusal_file.reason

    # --- Normal case ---
    target = tmp_path / "target"
    target.mkdir()
    (target / "one.py").write_text("print('a')", encoding="utf-8")
    (target / "two.py").write_text("print('b')", encoding="utf-8")
    (target / "notes.unknownext").write_text("stray", encoding="utf-8")

    files = [target / "one.py", target / "two.py", target / "notes.unknownext"]
    type_globs = {
        "python_module": ["*.py"],
        "empty_type": [],
        "absent_type": ["*.xyz"],
    }

    classified = {
        "python_module": [str(target / "one.py"), str(target / "two.py")],
    }
    unclassified = [str(target / "notes.unknownext")]

    with (
        patch.object(
            analyzer, "_collect_files", MagicMock(return_value=files)
        ) as mock_collect,
        patch.object(
            analyzer, "_load_type_globs", MagicMock(return_value=(type_globs, None))
        ) as mock_load_globs,
        patch.object(
            analyzer, "_classify", MagicMock(return_value=(classified, unclassified))
        ) as mock_classify,
        patch.object(
            analyzer, "_layout", MagicMock(return_value={"kind": "flat"})
        ) as mock_layout,
        patch.object(
            analyzer, "_suffix_histogram", MagicMock(return_value={".unknownext": 1})
        ) as mock_hist,
        patch.object(
            analyzer, "_render", MagicMock(return_value="RECON TEXT")
        ) as mock_render,
        patch("body.analyzers.target_reconnaissance_analyzer.logger") as mock_logger,
    ):
        result = asyncio.run(analyzer.execute(target))

    mock_collect.assert_called_once_with(target.resolve())
    mock_load_globs.assert_called_once()
    mock_classify.assert_called_once_with(files, type_globs)
    mock_layout.assert_called_once()
    mock_hist.assert_called_once_with(unclassified)
    mock_render.assert_called_once()
    mock_logger.info.assert_called_once()

    assert result.ok is True
    assert result.component_id == "target_reconnaissance_analyzer"
    assert result.phase == real_phase
    assert result.confidence == 1.0
    assert result.duration_sec >= 0.0
    assert result.metadata == {
        "rationale": "Deterministic registry-driven reconnaissance over the bound target."
    }

    expected_digest = hashlib.sha256(b"RECON TEXT").hexdigest()
    assert result.data["recon_digest"] == expected_digest
    assert result.data["recon_text"] == "RECON TEXT"

    raw = result.data["recon_raw"]
    assert raw["file_count"] == 3
    assert raw["layout"] == {"kind": "flat"}
    assert raw["artifact_types_present"] == {"python_module": 2}
    assert raw["artifact_type_examples"] == {
        "python_module": sorted(classified["python_module"])[:3]
    }
    assert raw["unclassified_count"] == 1
    assert raw["unclassified_suffixes"] == {".unknownext": 1}

    unavailable = result.data["unavailable"]
    topics = {u["topic"]: u["reason"] for u in unavailable}
    assert "artifact_type:empty_type" in topics
    assert "no discovery globs" in topics["artifact_type:empty_type"]
    assert "artifact_type:absent_type" in topics
    assert "no file in the target matches" in topics["artifact_type:absent_type"]
    assert "artifact_type:python_module" not in topics
    assert "contents" not in topics

    # --- Empty file set adds a "contents" unavailable topic ---
    with (
        patch.object(analyzer, "_collect_files", MagicMock(return_value=[])),
        patch.object(analyzer, "_load_type_globs", MagicMock(return_value=({}, None))),
        patch.object(analyzer, "_classify", MagicMock(return_value=({}, []))),
        patch.object(analyzer, "_layout", MagicMock(return_value={"kind": "empty"})),
        patch.object(analyzer, "_suffix_histogram", MagicMock(return_value={})),
        patch.object(analyzer, "_render", MagicMock(return_value="EMPTY")),
        patch("body.analyzers.target_reconnaissance_analyzer.logger"),
    ):
        empty_result = asyncio.run(analyzer.execute(target))

    empty_topics = {u["topic"]: u["reason"] for u in empty_result.data["unavailable"]}
    assert "contents" in empty_topics
    assert "no readable files" in empty_topics["contents"]
    assert empty_result.data["recon_raw"]["file_count"] == 0
    assert empty_result.data["recon_raw"]["unclassified_count"] == 0
    assert empty_result.data["recon_digest"] == hashlib.sha256(b"EMPTY").hexdigest()

    # --- A registry note is surfaced into the unavailable list ---
    class _Note:
        # ID: a821c765-efed-44a8-95de-bbf3344e427c
        def as_dict(self):
            return {"topic": "registry", "reason": "registry unavailable"}

    with (
        patch.object(analyzer, "_collect_files", MagicMock(return_value=files)),
        patch.object(
            analyzer, "_load_type_globs", MagicMock(return_value=({}, _Note()))
        ),
        patch.object(
            analyzer, "_classify", MagicMock(return_value=({}, list(map(str, files))))
        ),
        patch.object(analyzer, "_layout", MagicMock(return_value={"kind": "flat"})),
        patch.object(analyzer, "_suffix_histogram", MagicMock(return_value={})),
        patch.object(analyzer, "_render", MagicMock(return_value="NOTE")),
        patch("body.analyzers.target_reconnaissance_analyzer.logger"),
    ):
        note_result = asyncio.run(analyzer.execute(target))

    assert {"topic": "registry", "reason": "registry unavailable"} in note_result.data[
        "unavailable"
    ]
    assert note_result.ok is True
