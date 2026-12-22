from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from will.test_generation.artifacts import TestGenArtifactStore


# ID: 7384cb81-192d-42b0-a891-ae99caed8550
def test_TestGenArtifactStore_write_sandbox():
    file_handler = MagicMock()
    store = TestGenArtifactStore(file_handler)

    with patch("will.test_generation.artifacts.time") as mock_time:
        mock_time.strftime.return_value = "2024-01-01 00:00:00"

        path = store.write_sandbox(
            session_dir="/tmp/session",
            symbol="foo",
            passed=True,
            error="",
        )

    assert path == "/tmp/session/foo_sandbox.json"
    file_handler.write.assert_called_once()

    write_args = file_handler.write.call_args
    assert write_args[0][0] == "/tmp/session/foo_sandbox.json"

    payload = json.loads(write_args[0][1])
    assert payload["symbol"] == "foo"
    assert payload["passed"] is True
    assert payload["error"] == ""
    assert payload["timestamp"] == "2024-01-01 00:00:00"


# ID: 44d8b26f-faa6-47d1-b167-e55378ee3d45
def test_TestGenArtifactStore_write_validation():
    fh = MagicMock()
    store = TestGenArtifactStore(fh)

    path = store.write_validation(
        session_dir="/tmp/session",
        symbol="my_symbol",
        ok=True,
        error="",
        normalization="nfc",
    )

    assert path == "/tmp/session/my_symbol_validation.json"
    fh.write.assert_called_once()
    written_path, written_content = fh.write.call_args[0]
    assert written_path == "/tmp/session/my_symbol_validation.json"
    payload = json.loads(written_content)
    assert payload["symbol"] == "my_symbol"
    assert payload["validation_passed"] is True
    assert payload["error"] == ""
    assert payload["normalization"] == "nfc"
    assert "timestamp" in payload


# ID: f82bbbd3-4f7c-401a-89e6-12ec0ab81aa6
def test_TestGenArtifactStore_write_generated():
    file_handler = MagicMock()
    store = TestGenArtifactStore(file_handler)

    code = "def foo():\n    return 42\n"

    result = store.write_generated("/tmp/session", "foo", code)

    expected_path = "/tmp/session/foo_generated.py"
    assert result == expected_path
    file_handler.write.assert_called_once_with(expected_path, code)


# ID: 67a424e0-5082-4fc9-8929-5b0343914ee7
def test_TestGenArtifactStore_write_normalized():
    file_handler = MagicMock()
    store = TestGenArtifactStore(file_handler)

    session_dir = "/tmp/sessions/abc123"
    symbol = "my_symbol"
    code = "def foo():\n    return 42\n"
    method = "ruff-format"

    result = store.write_normalized(session_dir, symbol, code, method)

    expected_path = f"{session_dir}/{symbol}_normalized.py"
    assert result == expected_path

    file_handler.write.assert_called_once_with(
        expected_path,
        f"# Normalization: {method}\n" + code,
    )


# ID: ab18f1ca-2bbf-4af0-b0e3-8c4033fcf1ea
def test_TestGenArtifactStore_write_response():
    file_handler = MagicMock()
    store = TestGenArtifactStore(file_handler)

    result = store.write_response("/tmp/session", "my_symbol", "the response body")

    assert result == "/tmp/session/my_symbol_response.txt"
    file_handler.write.assert_called_once_with(
        "/tmp/session/my_symbol_response.txt", "the response body"
    )


# ID: d3d14d58-727a-4a9f-acea-c7345ec25fe3
def test_TestGenArtifactStore_write_prompt():
    mock_fh = MagicMock()
    store = TestGenArtifactStore(mock_fh)

    result = store.write_prompt("/sessions/s1", "sym", "hello prompt")

    expected_path = "/sessions/s1/sym_prompt.txt"
    assert result == expected_path
    mock_fh.write.assert_called_once_with(expected_path, "hello prompt")





# ID: c3fbf985-a26d-4e3d-afb1-1f133e6e8165
def test_TestGenArtifactStore():
    file_handler = MagicMock()
    store = TestGenArtifactStore(file_handler)

    prompt_path = store.write_prompt("/tmp/session", "my_symbol", "hello prompt")
    assert prompt_path == "/tmp/session/my_symbol_prompt.txt"
    file_handler.write.assert_called_with(
        "/tmp/session/my_symbol_prompt.txt", "hello prompt"
    )

    response_path = store.write_response("/tmp/session", "my_symbol", "hello response")
    assert response_path == "/tmp/session/my_symbol_response.txt"
    file_handler.write.assert_called_with(
        "/tmp/session/my_symbol_response.txt", "hello response"
    )

    normalized_path = store.write_normalized(
        "/tmp/session", "my_symbol", "x = 1", "ruff"
    )
    assert normalized_path == "/tmp/session/my_symbol_normalized.py"
    file_handler.write.assert_called_with(
        "/tmp/session/my_symbol_normalized.py", "# Normalization: ruff\nx = 1"
    )

    generated_path = store.write_generated("/tmp/session", "my_symbol", "def f(): pass")
    assert generated_path == "/tmp/session/my_symbol_generated.py"
    file_handler.write.assert_called_with(
        "/tmp/session/my_symbol_generated.py", "def f(): pass"
    )

    validation_path = store.write_validation(
        "/tmp/session", "my_symbol", True, "", "ruff"
    )
    assert validation_path == "/tmp/session/my_symbol_validation.json"
    assert (
        file_handler.write.call_args[0][0] == "/tmp/session/my_symbol_validation.json"
    )
    assert '"validation_passed": true' in file_handler.write.call_args[0][1]

    sandbox_path = store.write_sandbox("/tmp/session", "my_symbol", False, "boom")
    assert sandbox_path == "/tmp/session/my_symbol_sandbox.json"
    assert file_handler.write.call_args[0][0] == "/tmp/session/my_symbol_sandbox.json"
    assert '"passed": false' in file_handler.write.call_args[0][1]
