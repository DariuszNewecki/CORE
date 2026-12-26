from __future__ import annotations

from shared.infrastructure.intent.external_run_seed import SeedError


# ID: 02ecf3bf-3f30-4650-aa0a-125f9472ca4a
def test_SeedError():
    error = SeedError("refused: seed document out of date")

    assert isinstance(error, Exception)
    assert "refused" in str(error)
    assert error.args == ("refused: seed document out of date",)


from shared.infrastructure.intent.external_run_seed import (
    validate_isolated_database_name,
)


# ID: d621d3b0-d671-4391-b205-7bf56a2d8033
def test_validate_isolated_database_name() -> None:
    # Happy path: a disposable-shaped database name is accepted without error.
    result = validate_isolated_database_name("core_unitd_0123456789abcdef")
    assert result is None


from pathlib import Path

from shared.infrastructure.intent.external_run_seed import SeedDocument


# ID: f6436569-abcb-48d8-b7df-bdcf01ae586e
def test_SeedDocument():
    resources = (
        {"name": "alpha", "kind": "resource"},
        {"name": "beta", "kind": "resource"},
    )
    assignments = ({"name": "a1"},)
    system_config = {"enabled": True}
    source_dir = Path("/tmp/seed")
    file_hashes = {"seed.yaml": "abc123"}

    doc = SeedDocument(
        resources=resources,
        assignments=assignments,
        system_config=system_config,
        source_dir=source_dir,
        file_hashes=file_hashes,
    )

    assert doc.resources == resources
    assert doc.assignments == assignments
    assert doc.system_config == system_config
    assert doc.source_dir == source_dir
    assert doc.file_hashes == file_hashes

    found = doc.resource("beta")
    assert found == {"name": "beta", "kind": "resource"}

    assert doc.resource("missing") is None

    default_doc = SeedDocument(
        resources=(),
        assignments=(),
        system_config={},
        source_dir=source_dir,
    )
    assert default_doc.resource("alpha") is None
    assert default_doc.file_hashes == {}


# ID: 291c79c1-f203-4afc-814a-f485ee77da53
def test_SeedDocument_resource():
    resources = [
        {"name": "alpha", "kind": "file"},
        {"name": "beta", "kind": "note"},
    ]
    seed = SeedDocument(
        resources=resources,
        assignments={},
        system_config={},
        source_dir="/tmp/src",
    )

    result = seed.resource("beta")

    assert result == {"name": "beta", "kind": "note"}


from unittest.mock import patch

from shared.infrastructure.intent.external_run_seed import load_seed_document


# ID: fbede57f-c86e-4ea2-b13a-76f76df5d779
def test_load_seed_document(tmp_path: Path) -> None:
    res_dir = tmp_path / "llm_resources"
    res_dir.mkdir()
    (res_dir / "alpha.yaml").write_text("name: alpha\n")

    (tmp_path / "assignments.yaml").write_text(
        "assignments:\n"
        "  - role: planner\n"
        "    resource: alpha\n"
        "    priority: 1\n"
        "    is_active: true\n"
    )

    (tmp_path / "system_config.yaml").write_text(
        "operating_mode: hybrid\nllm_enabled: true\n"
    )

    docs = {
        tmp_path / "llm_resources" / "alpha.yaml": {"name": "alpha"},
        tmp_path / "assignments.yaml": {
            "assignments": [
                {
                    "role": "planner",
                    "resource": "alpha",
                    "priority": 1,
                    "is_active": True,
                }
            ]
        },
        tmp_path / "system_config.yaml": {
            "operating_mode": "hybrid",
            "llm_enabled": True,
        },
    }

    # ID: 143d208f-cd14-4a0d-b099-52f4a59d3a0b
    def fake_load_yaml(path: Path):
        return docs[Path(path)]

    with patch(
        "shared.infrastructure.intent.external_run_seed._load_yaml",
        side_effect=fake_load_yaml,
    ):
        seed = load_seed_document(tmp_path)

    assert len(seed.resources) == 1
    assert seed.resources[0]["name"] == "alpha"
    assert len(seed.assignments) == 1
    assert seed.assignments[0]["role"] == "planner"
    assert seed.system_config == {"operating_mode": "hybrid", "llm_enabled": True}
    assert Path(seed.source_dir) == tmp_path
    assert set(seed.file_hashes) == {
        "llm_resources/alpha.yaml",
        "assignments.yaml",
        "system_config.yaml",
    }


from shared.infrastructure.intent.external_run_seed import check_seed_serves_roles


# ID: 8c04025e-6d95-4599-bb91-aef1d7dde5b7
def test_check_seed_serves_roles(tmp_path: Path):
    seed = SeedDocument(
        source_dir=tmp_path,
        system_config={"operating_mode": "hybrid"},
        resources=[
            {
                "name": "planner_llm",
                "locality": "local",
                "is_available": True,
                "provided_capabilities": ["planning", "reasoning"],
            },
            {
                "name": "review_llm",
                "locality": "remote",
                "is_available": True,
                "provided_capabilities": ["reviewing"],
            },
        ],
        assignments=[],
    )

    required_capabilities_by_role = {
        "Planner": frozenset({"planning"}),
        "Reviewer": frozenset({"reviewing"}),
    }

    result = check_seed_serves_roles(
        seed,
        required_capabilities_by_role,
        secret_present=frozenset({"review_llm"}),
    )

    assert result is None


from unittest.mock import MagicMock

from shared.infrastructure.intent.external_run_seed import seed_manifest


# ID: a539755f-fb54-470d-80bb-5a23a488a62c
def test_seed_manifest():
    seed = MagicMock()
    seed.resources = [
        {
            "name": "gpt4",
            "model_name": "gpt-4",
            "api_url": "https://api.example.com/v1",
            "model_digest": "sha256:abc",
        },
        {
            "name": "llama",
            "model_name": "llama-3",
            "locality": "remote",
            "api_url": "https://llama.example.org:8080",
            "model_digest": "sha256:def",
        },
    ]
    seed.assignments = [
        {"role": "planner", "priority": 2, "resource": "llama", "extra": 1},
        {"role": "planner", "priority": 1, "resource": "gpt4"},
        {"role": "coder", "priority": 1, "resource": "gpt4"},
    ]
    seed.system_config = {"max_retries": 3, "temperature": 0.2}
    seed.file_hashes = {
        "llm_resources/gpt4.yaml": "aaa111",
        "llm_resources/llama.yaml": "bbb222",
        "other/file.yaml": "ccc333",
    }

    verified_digests = {"gpt4": "verified-gpt4"}
    prompts = [{"id": "b"}, {"id": "a"}]
    roles = [{"role": "planner"}, {"role": "coder"}]

    result = seed_manifest(
        seed,
        verified_digests=verified_digests,
        prompts=prompts,
        roles=roles,
    )

    assert result["resources"] == [
        {
            "name": "gpt4",
            "model_name": "gpt-4",
            "locality": "local",
            "api_url_host": "api.example.com",
            "pinned_digest": "sha256:abc",
            "verified_digest": "verified-gpt4",
            "definition_sha256": "aaa111",
        },
        {
            "name": "llama",
            "model_name": "llama-3",
            "locality": "remote",
            "api_url_host": "llama.example.org",
            "pinned_digest": "sha256:def",
            "verified_digest": None,
            "definition_sha256": "bbb222",
        },
    ]
    assert result["assignments"] == [
        {"role": "coder", "priority": 1, "resource": "gpt4"},
        {"role": "planner", "priority": 1, "resource": "gpt4"},
        {"role": "planner", "priority": 2, "resource": "llama", "extra": 1},
    ]
    assert result["system_config"] == {"max_retries": 3, "temperature": 0.2}
    assert result["prompts"] == [{"id": "a"}, {"id": "b"}]
    assert result["roles"] == [{"role": "coder"}, {"role": "planner"}]
    assert list(result["seed_files"].keys()) == [
        "llm_resources/gpt4.yaml",
        "llm_resources/llama.yaml",
        "other/file.yaml",
    ]
    assert result["seed_files"]["llm_resources/llama.yaml"] == "bbb222"


import hashlib
import json

from shared.infrastructure.intent.external_run_seed import seed_hash


# ID: c05b332b-de7e-411c-a5bb-04e3d7bfcb5f
def test_seed_hash():
    manifest = {"b": 2, "a": 1, "nested": {"y": "z", "x": "w"}}

    result = seed_hash(manifest)

    expected_text = json.dumps(
        manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    )
    expected = hashlib.sha256(expected_text.encode("utf-8")).hexdigest()

    assert result == expected

    # Deterministic and independent of insertion order.
    assert seed_hash({"nested": {"x": "w", "y": "z"}, "a": 1, "b": 2}) == expected


from shared.infrastructure.intent.external_run_seed import probe_ollama_digest


# ID: e22fbff0-cbc6-4578-8541-67df8626f330
def test_probe_ollama_digest():
    mock_response = MagicMock()
    mock_response.json.return_value = {
        "models": [
            {"name": "other-model", "model": "other-model", "digest": "abc123"},
            {
                "name": "llama3:latest",
                "model": "llama3:latest",
                "digest": "sha256:deadbeef",
            },
        ]
    }
    mock_response.raise_for_status.return_value = None

    with patch("httpx.get", return_value=mock_response) as mock_get:
        digest = probe_ollama_digest("http://localhost:11434/", "llama3:latest")

    mock_get.assert_called_once_with("http://localhost:11434/api/tags", timeout=10.0)
    mock_response.raise_for_status.assert_called_once()
    assert digest == "sha256:deadbeef"
