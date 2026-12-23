from __future__ import annotations

from unittest.mock import MagicMock, patch


# ID: 8626f4e5-8a91-48de-8152-eb99c9def1be
def test_ContextSerializer(tmp_path):
    from shared.infrastructure.context.serializers import ContextSerializer

    # to_yaml writes through the provided file_handler
    packet = {"header": {"id": "abc"}, "phase": "build"}
    mock_handler = MagicMock()
    mock_handler.write_runtime_text = MagicMock(return_value=MagicMock(status="ok"))

    with patch(
        "shared.infrastructure.context.serializers._to_repo_relative_path",
        return_value="relative/path.yaml",
    ):
        ContextSerializer.to_yaml(packet, "some/path.yaml", file_handler=mock_handler)

    mock_handler.write_runtime_text.assert_called_once()
    args, _ = mock_handler.write_runtime_text.call_args
    assert args[0] == "relative/path.yaml"
    assert "phase" in args[1]

    # to_yaml without file_handler is a no-op
    ContextSerializer.to_yaml(packet, "some/path.yaml", file_handler=None)

    # from_yaml reads YAML from disk
    yaml_file = tmp_path / "packet.yaml"
    yaml_file.write_text("phase: build\nheader:\n  id: abc\n", encoding="utf-8")
    loaded = ContextSerializer.from_yaml(str(yaml_file))
    assert loaded["phase"] == "build"
    assert loaded["header"]["id"] == "abc"

    # empty file yields empty dict
    empty_file = tmp_path / "empty.yaml"
    empty_file.write_text("", encoding="utf-8")
    assert ContextSerializer.from_yaml(str(empty_file)) == {}

    # estimate_tokens is len // 4
    assert ContextSerializer.estimate_tokens("abcdefgh") == 2
    assert ContextSerializer.estimate_tokens("abc") == 0

    # compute_packet_hash is deterministic and ignores unknown keys
    h1 = ContextSerializer.compute_packet_hash(packet)
    h2 = ContextSerializer.compute_packet_hash(dict(packet, ignored="value"))
    assert h1 == h2
    assert len(h1) == 64
    assert h1 != ContextSerializer.compute_packet_hash({"phase": "other"})

    # compute_cache_key is deterministic and ignores unrelated keys
    payload = {"goal": "g", "phase": "build", "workflow_id": "wf1"}
    k1 = ContextSerializer.compute_cache_key(payload)
    k2 = ContextSerializer.compute_cache_key(dict(payload, unrelated="x"))
    assert k1 == k2
    assert len(k1) == 64
    assert k1 != ContextSerializer.compute_cache_key(dict(payload, phase="review"))


from shared.infrastructure.context.serializers import ContextSerializer


# ID: ccc3f4d1-9f32-44af-bb99-241fa6eafd75
def test_ContextSerializer_to_yaml():
    packet = {"key": "value", "nested": {"a": 1}}
    output_path = "context/packet.yaml"

    mock_handler = MagicMock()
    mock_handler.write_runtime_text.return_value = MagicMock(status="ok")

    with patch(
        "shared.infrastructure.context.serializers._to_repo_relative_path",
        return_value="context/packet.yaml",
    ):
        ContextSerializer.to_yaml(packet, output_path, file_handler=mock_handler)

    mock_handler.write_runtime_text.assert_called_once()
    call_args = mock_handler.write_runtime_text.call_args
    assert call_args[0][0] == "context/packet.yaml"
    assert "key: value" in call_args[0][1]


import os
import tempfile


# ID: 10c436a0-3dfe-4c00-aff0-82ffc7866a4d
def test_ContextSerializer_from_yaml():
    yaml_content = "key: value\nnumber: 42\n"
    with tempfile.NamedTemporaryFile(
        "w", suffix=".yaml", delete=False, encoding="utf-8"
    ) as f:
        f.write(yaml_content)
        temp_path = f.name

    try:
        with patch("shared.infrastructure.context.serializers.logger") as mock_logger:
            result = ContextSerializer.from_yaml(temp_path)
            assert result == {"key": "value", "number": 42}
            mock_logger.debug.assert_called_once_with(
                "Loaded context packet from %s", temp_path
            )
    finally:
        os.unlink(temp_path)


# ID: c6fdbe5a-f6bc-4f70-80aa-37c74c453154
def test_ContextSerializer_estimate_tokens():
    serializer = ContextSerializer()
    result = serializer.estimate_tokens("a" * 400)
    assert result == 100


import hashlib
import json


# ID: a7f678c0-32b2-41f5-8d59-a25ceb53aece
def test_ContextSerializer_compute_packet_hash():
    assert hasattr(ContextSerializer, "compute_packet_hash")

    compute_packet_hash = ContextSerializer.compute_packet_hash

    packet = {
        "header": {"id": "pkt-1"},
        "phase": "plan",
        "constitution": {"version": 1},
        "policy": {"retention": "30d"},
        "constraints": {"max_tokens": 100},
        "evidence": [{"source": "doc"}],
        "runtime": {"env": "test"},
        "extra_ignored": "should not affect hash",
    }

    result = compute_packet_hash(packet)

    expected_canonical = {
        "header": packet["header"],
        "phase": packet["phase"],
        "constitution": packet["constitution"],
        "policy": packet["policy"],
        "constraints": packet["constraints"],
        "evidence": packet["evidence"],
        "runtime": packet["runtime"],
    }
    expected = hashlib.sha256(
        json.dumps(expected_canonical, sort_keys=True, default=str).encode()
    ).hexdigest()

    assert isinstance(result, str)
    assert result == expected
    assert len(result) == 64





# ID: 8c305f64-09d3-4478-a69a-5838cbdabe11
def test_ContextSerializer_compute_cache_key():
    payload = {
        "goal": "build feature",
        "trigger": "manual",
        "phase": "plan",
        "workflow_id": "wf-1",
        "stage_id": "st-2",
        "target_files": ["a.py", "b.py"],
        "target_symbols": ["Foo"],
        "target_paths": ["src"],
        "include_constitution": True,
        "include_policy": False,
        "include_symbols": True,
        "include_vectors": False,
        "include_runtime": True,
        "ignored_extra_field": "should not matter",
    }

    with patch("shared.infrastructure.context.serializers.logger") as mock_logger:
        result = ContextSerializer.compute_cache_key(payload)

    expected_fields = {
        "goal": payload["goal"],
        "trigger": payload["trigger"],
        "phase": payload["phase"],
        "workflow_id": payload["workflow_id"],
        "stage_id": payload["stage_id"],
        "target_files": payload["target_files"],
        "target_symbols": payload["target_symbols"],
        "target_paths": payload["target_paths"],
        "include_constitution": payload["include_constitution"],
        "include_policy": payload["include_policy"],
        "include_symbols": payload["include_symbols"],
        "include_vectors": payload["include_vectors"],
        "include_runtime": payload["include_runtime"],
    }
    expected_json = json.dumps(expected_fields, sort_keys=True, default=str)
    expected_key = hashlib.sha256(expected_json.encode()).hexdigest()

    assert result == expected_key
    assert isinstance(result, str)
    assert len(result) == 64
    mock_logger.debug.assert_called_once()
