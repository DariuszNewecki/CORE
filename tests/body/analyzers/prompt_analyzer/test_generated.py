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
