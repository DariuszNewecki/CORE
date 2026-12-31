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


# ID: b931585f-8fe7-429d-999a-e9ddcc3e26dc
def test_ScoutAnalyzer_execute(tmp_path, monkeypatch):
    import body.analyzers.scout_analyzer as mod

    analyzer = ScoutAnalyzer()
    if not hasattr(analyzer, "component_id") or analyzer.component_id is None:
        analyzer.component_id = "scout"
    if not hasattr(analyzer, "phase") or analyzer.phase is None:
        from shared.component_primitive import ComponentPhase

        analyzer.phase = (
            ComponentPhase.PHASE_1 if hasattr(ComponentPhase, "PHASE_1") else "phase"
        )

    loop = asyncio.new_event_loop()
    try:
        # --- Failure case 1: path is not a directory (early return) ---
        not_a_dir = tmp_path / "does_not_exist"
        res_bad_path = loop.run_until_complete(analyzer.execute(not_a_dir))
        assert res_bad_path.ok is False
        assert "error" in res_bad_path.data
        assert str(not_a_dir.resolve()) in res_bad_path.data["error"]
        assert res_bad_path.confidence == 0.0
        assert res_bad_path.component_id == analyzer.component_id
        assert res_bad_path.phase == analyzer.phase

        # A file instead of directory
        a_file = tmp_path / "file.txt"
        a_file.write_text("hi")
        res_file = loop.run_until_complete(analyzer.execute(a_file))
        assert res_file.ok is False
        assert "Not a directory" in res_file.data["error"]
        assert res_file.confidence == 0.0

        # --- Failure case 2: extraction raises -> caught, logger.error called ---
        repo_dir = tmp_path / "repo"
        repo_dir.mkdir()

        fake_logger = MagicMock()
        monkeypatch.setattr(mod, "logger", fake_logger)

        # ID: ed31ef2f-a318-4031-92e7-bc74b9106d87
        def boom(_target):
            raise RuntimeError("boom extraction")

        with patch.object(mod, "_extract_repo_signals", side_effect=boom):
            res_exc = loop.run_until_complete(analyzer.execute(repo_dir))
        assert res_exc.ok is False
        assert res_exc.data.get("error") == "boom extraction"
        assert res_exc.confidence == 0.0
        assert fake_logger.error.called

        # --- Normal case ---
        raw = {"total_py_files": 3, "files_parsed": 2, "signals": [1, 2, 3]}
        text = "report-text-xyz"
        expected_key = hashlib.sha256(text.encode()).hexdigest()[:16]

        with patch.object(mod, "_extract_repo_signals", return_value=raw) as m_ext:
            with patch.object(mod, "_format_signal_report", return_value=text) as m_fmt:
                res_ok = loop.run_until_complete(analyzer.execute(repo_dir))

        m_ext.assert_called_once()
        m_fmt.assert_called_once_with(raw)
        assert res_ok.ok is True
        assert res_ok.data["signals_text"] == text
        assert res_ok.data["signals_raw"] == raw
        assert res_ok.data["cache_key"] == expected_key
        assert res_ok.confidence == 1.0
        assert res_ok.component_id == analyzer.component_id
        assert res_ok.duration_sec >= 0.0
        assert res_ok.metadata["repo_path"] == str(repo_dir.resolve())
        assert res_ok.metadata["py_files"] == 3
        assert res_ok.metadata["files_parsed"] == 2
    finally:
        loop.close()
