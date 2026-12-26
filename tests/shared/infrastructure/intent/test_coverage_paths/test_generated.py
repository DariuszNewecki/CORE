from __future__ import annotations

import pytest

from shared.infrastructure.intent.test_coverage_paths import InstrumentUnavailable


# ID: a2be4436-c833-4714-9558-cf5b9af10146
def test_InstrumentUnavailable():
    with pytest.raises(InstrumentUnavailable) as exc_info:
        raise InstrumentUnavailable("source root unreachable")
    assert "source root unreachable" in str(exc_info.value)
    assert exc_info.value.__class__.__name__ == "InstrumentUnavailable"


from unittest.mock import MagicMock, patch


# ID: 41f53be9-5bcd-420b-9d9f-48061ffd4e80
def test_load_test_coverage_config() -> None:
    from shared.infrastructure.intent.test_coverage_paths import (
        load_test_coverage_config,
    )

    expected_config = {
        "source_root": "lib",
        "test_root": "spec",
        "test_file_suffix": "/test_auto.py",
        "excluded_filenames": ["__init__.py", "conftest.py"],
    }

    mock_repo = MagicMock()
    mock_repo.resolve_rel.return_value = (
        "/abs/path/enforcement/config/test_coverage.yaml"
    )
    mock_repo.load_document.return_value = expected_config

    with patch(
        "shared.infrastructure.intent.intent_repository.get_intent_repository",
        return_value=mock_repo,
    ):
        result = load_test_coverage_config()

    assert result == expected_config
    mock_repo.resolve_rel.assert_called_once_with(
        "enforcement/config/test_coverage.yaml"
    )
    mock_repo.load_document.assert_called_once_with(
        "/abs/path/enforcement/config/test_coverage.yaml"
    )


from shared.infrastructure.intent.test_coverage_paths import source_to_test_path


# ID: 0d5e8b6a-47b2-491d-9550-fcb7a79252a7
def test_source_to_test_path():
    config = {
        "source_root": "src",
        "test_root": "tests",
        "test_file_suffix": "/test_generated.py",
    }

    result = source_to_test_path("src/foo/bar.py", config=config)

    assert result == "tests/foo/bar/test_generated.py"
