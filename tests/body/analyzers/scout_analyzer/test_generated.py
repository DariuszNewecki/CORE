from __future__ import annotations

import asyncio
import hashlib
from unittest.mock import MagicMock, patch

from body.analyzers.scout_analyzer import ScoutAnalyzer
from shared.component_primitive import ComponentResult


# ID: e88a468b-c891-473b-8eed-2cef848b2fd6
def test_ScoutAnalyzer(tmp_path):
    analyzer = ScoutAnalyzer()
    analyzer.populate_mock = MagicMock() if hasattr(analyzer, "populate_mock") else None

    real_phase = analyzer.phase
    real_component_id = analyzer.component_id

    # ---- Failure case 1: not a directory (early return) ----
    missing = tmp_path / "does_not_exist"
    result = asyncio.run(analyzer.execute(missing))
    assert isinstance(result, ComponentResult)
    assert result.ok is False
    assert result.confidence == 0.0
    assert result.component_id == real_component_id
    assert result.phase == real_phase
    assert result.data["error"] == f"Not a directory: {missing.resolve()}"

    # ---- Failure case 2: extraction raises -> caught, logged, ok=False ----
    boom = RuntimeError("kaboom")
    with (
        patch(
            "body.analyzers.scout_analyzer._extract_repo_signals",
            side_effect=boom,
        ),
        patch("body.analyzers.scout_analyzer.logger") as mock_logger,
    ):
        result = asyncio.run(analyzer.execute(tmp_path))
    assert result.ok is False
    assert result.confidence == 0.0
    assert result.component_id == real_component_id
    assert result.phase == real_phase
    assert result.data["error"] == "kaboom"
    mock_logger.error.assert_called_once()
    # message references the failure reason
    assert "kaboom" in str(mock_logger.error.call_args)

    # ---- Failure case 3: formatting raises -> also caught ----
    raw = {"total_py_files": 3, "files_parsed": 2, "other": 1}
    with (
        patch(
            "body.analyzers.scout_analyzer._extract_repo_signals",
            return_value=raw,
        ) as mock_extract,
        patch(
            "body.analyzers.scout_analyzer._format_signal_report",
            side_effect=ValueError("format failed"),
        ),
        patch("body.analyzers.scout_analyzer.logger") as mock_logger,
    ):
        result = asyncio.run(analyzer.execute(tmp_path))
    assert result.ok is False
    assert result.confidence == 0.0
    assert result.data["error"] == "format failed"
    mock_extract.assert_called_once()
    mock_logger.error.assert_called_once()

    # ---- Success case ----
    text = "signal report text"
    expected_key = hashlib.sha256(text.encode()).hexdigest()[:16]
    with (
        patch(
            "body.analyzers.scout_analyzer._extract_repo_signals",
            return_value=raw,
        ) as mock_extract,
        patch(
            "body.analyzers.scout_analyzer._format_signal_report",
            return_value=text,
        ) as mock_format,
    ):
        result = asyncio.run(analyzer.execute(str(tmp_path)))

    mock_extract.assert_called_once()
    mock_format.assert_called_once_with(raw)

    assert isinstance(result, ComponentResult)
    assert result.ok is True
    assert result.confidence == 1.0
    assert result.component_id == real_component_id
    assert result.phase == real_phase
    assert result.duration_sec >= 0
    assert result.data["signals_text"] == text
    assert result.data["signals_raw"] == raw
    assert result.data["cache_key"] == expected_key
    assert result.metadata["repo_path"] == str(tmp_path.resolve())
    assert result.metadata["py_files"] == 3
    assert result.metadata["files_parsed"] == 2
