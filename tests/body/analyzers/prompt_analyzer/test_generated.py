from __future__ import annotations

import asyncio
from pathlib import Path

from body.analyzers.prompt_analyzer import PromptAnalyzer


# ID: 9f6c14d0-9fbf-41c9-88e2-fb3131df44ad
def test_PromptAnalyzer(tmp_path, monkeypatch):
    analyzer = PromptAnalyzer()

    # 1. Missing prompt_root -> constitutional boundary error
    result = asyncio.run(
        analyzer.execute(
            template_name="fix_line_length", context_data={}, prompt_root=None
        )
    )
    assert result.ok is False
    assert result.confidence == 0.0
    assert "prompt_root" in result.data["error"]

    # 2. Template not found -> early return error
    result = asyncio.run(
        analyzer.execute(
            template_name="missing_template", context_data={}, prompt_root=tmp_path
        )
    )
    assert result.ok is False
    assert result.confidence == 0.0
    assert "Template not found: missing_template" in result.data["error"]

    # Create a template with two placeholders
    template_file = tmp_path / "fix_line_length.txt"
    template_file.write_text("Source: {source_code}\nGoal: {goal}", encoding="utf-8")

    # 3. Normal case: all required keys provided
    result = asyncio.run(
        analyzer.execute(
            template_name="fix_line_length",
            context_data={"source_code": "x = 1", "goal": "fix"},
            prompt_root=tmp_path,
        )
    )
    assert result.ok is True
    assert result.confidence == 1.0
    assert set(result.data["required_keys"]) == {"source_code", "goal"}
    assert result.data["missing_keys"] == []
    assert result.data["final_prompt"] == "Source: x = 1\nGoal: fix"
    assert result.metadata["readiness"] == "READY"
    assert result.metadata["template_name"] == "fix_line_length"

    # 4. Partial context: one of two keys missing -> confidence 0.5
    result = asyncio.run(
        analyzer.execute(
            template_name="fix_line_length",
            context_data={"source_code": "x = 1"},
            prompt_root=tmp_path,
        )
    )
    assert result.ok is False  # confidence 0.5 not > 0.8
    assert result.confidence == 0.5
    assert result.data["missing_keys"] == ["goal"]
    # confidence == 0.5 is not > 0.5, so no final prompt built
    assert result.data["final_prompt"] is None
    assert result.metadata["readiness"] == "THIN"

    # 5. Exception raised inside try (e.g. unreadable template) -> caught, logged, ok False
    bad_template = tmp_path / "broken_template.txt"
    bad_template.write_text("Hello {name}", encoding="utf-8")

    original_read_text = Path.read_text

    def _raise_read_text(self, *args, **kwargs):
        if self.name == "broken_template.txt":
            raise OSError("disk read error")
        return original_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", _raise_read_text)
    result = asyncio.run(
        analyzer.execute(
            template_name="broken_template",
            context_data={"name": "world"},
            prompt_root=tmp_path,
        )
    )

    assert result.ok is False
    assert result.confidence == 0.0
    assert result.data["error"] == "disk read error"


from unittest.mock import MagicMock, patch


# ID: a8ae0b6c-6a4c-4879-a172-a6758c691b2d
def test_PromptAnalyzer_execute(tmp_path: Path) -> None:
    analyzer = PromptAnalyzer()
    component_id = analyzer.component_id
    phase = analyzer.phase

    # 1. Missing prompt_root -> early failure, no template access needed
    res = asyncio.run(analyzer.execute("fix_line_length", {"source_code": "x"}))
    assert res.ok is False
    assert res.confidence == 0.0
    assert res.component_id == component_id
    assert "prompt_root" in res.data["error"]

    # 2. Template not found -> early failure
    res = asyncio.run(
        analyzer.execute("missing_template", {"source_code": "x"}, prompt_root=tmp_path)
    )
    assert res.ok is False
    assert res.confidence == 0.0
    assert "Template not found" in res.data["error"]
    assert "missing_template" in res.data["error"]

    # 3. Full context -> ready, confidence 1.0, prompt assembled
    template = "Fix {source_code} for {goal}"
    (tmp_path / "good.txt").write_text(template, encoding="utf-8")

    res = asyncio.run(
        analyzer.execute(
            "good",
            {"source_code": "a=1", "goal": "style"},
            prompt_root=tmp_path,
        )
    )
    assert res.ok is True
    assert res.confidence == 1.0
    assert res.data["final_prompt"] == "Fix a=1 for style"
    assert res.data["template_used"] == str(tmp_path / "good.txt")
    assert set(res.data["required_keys"]) == {"source_code", "goal"}
    assert res.data["missing_keys"] == []
    assert res.metadata["readiness"] == "READY"
    assert res.metadata["template_name"] == "good"
    assert res.duration_sec >= 0.0

    # 4. Partially missing context (1 of 3 missing -> confidence ~0.667)
    #    final_prompt still produced with warning placeholder; ok False.
    template = "{source_code} {goal} {rules}"
    (tmp_path / "partial.txt").write_text(template, encoding="utf-8")

    res = asyncio.run(
        analyzer.execute(
            "partial",
            {"source_code": "a=1", "goal": "style"},
            prompt_root=tmp_path,
        )
    )
    assert res.ok is False
    assert 0.6 < res.confidence < 0.7
    assert res.data["missing_keys"] == ["rules"]
    assert res.metadata["readiness"] == "THIN"
    assert "WARNING" in res.data["final_prompt"]
    assert "a=1" in res.data["final_prompt"]

    # 5. Confidence <= 0.5 -> final_prompt is None
    template = "{a} {b} {c} {d}"
    (tmp_path / "thin.txt").write_text(template, encoding="utf-8")

    res = asyncio.run(
        analyzer.execute(
            "thin",
            {"a": "1"},
            prompt_root=tmp_path,
        )
    )
    assert res.ok is False
    assert res.confidence == 0.25
    assert res.data["final_prompt"] is None
    assert set(res.data["missing_keys"]) == {"b", "c", "d"}
    assert res.metadata["readiness"] == "THIN"

    # 6. No placeholders at all -> confidence 1.0, ok True
    (tmp_path / "empty.txt").write_text("no placeholders here", encoding="utf-8")

    res = asyncio.run(analyzer.execute("empty", {}, prompt_root=tmp_path))
    assert res.ok is True
    assert res.confidence == 1.0
    assert res.data["missing_keys"] == []
    assert res.data["final_prompt"] == "no placeholders here"
    assert res.metadata["readiness"] == "READY"

    # 7. Exception path: read_text raises -> caught and returned as error result
    (tmp_path / "boom.txt").write_text("hello {x}", encoding="utf-8")

    fake_path = MagicMock()
    fake_path.exists.return_value = True
    fake_path.read_text.side_effect = OSError("disk failure")
    fake_path.__str__.return_value = str(tmp_path / "boom.txt")
    fake_root = MagicMock()
    fake_root.__truediv__.return_value = fake_path

    with patch("body.analyzers.prompt_analyzer.logger") as mock_logger:
        res = asyncio.run(analyzer.execute("boom", {"x": "y"}, prompt_root=fake_root))
    assert res.ok is False
    assert res.confidence == 0.0
    assert res.data["error"] == "disk failure"
    assert res.component_id == component_id
    assert res.phase == phase
    mock_logger.error.assert_called_once()
