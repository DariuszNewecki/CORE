from __future__ import annotations

from unittest.mock import MagicMock, patch


# ID: 3cfff904-b7b6-4200-89b1-3305ffa1a022
def test_PromptModelManifest():
    from shared.ai.prompt_model import PromptModelManifest

    mock_config = MagicMock()
    mock_config.llm.default_max_tokens = 2048

    with patch(
        "shared.ai.prompt_model.load_operational_config",
        return_value=mock_config,
    ):
        manifest = PromptModelManifest(
            id="example_prompt",
            version="1.0.0",
            role="assistant",
            description="An example prompt model manifest",
        )

        assert manifest.id == "example_prompt"
        assert manifest.version == "1.0.0"
        assert manifest.role == "assistant"
        assert manifest.description == "An example prompt model manifest"
        assert manifest.required_inputs == []
        assert manifest.optional_inputs == []
        assert manifest.output_format == "raw_text"
        assert manifest.output_max_length == 0
        assert manifest.output_must_contain == []
        assert manifest.output_must_not_contain == []
        assert manifest.output_json_schema is None
        assert manifest.model_preference == ""
        assert manifest.model_max_tokens == 2048
        assert manifest.temperature is None
        assert manifest.success_criteria == ""
        assert manifest.scope_layers == []
        assert manifest.adr_anchor is None


from shared.ai.prompt_model import PromptModelArtifact, PromptModelManifest


# ID: cc2ddb62-839a-4924-8d6d-c6e8e77213a3
def test_PromptModelArtifact():
    manifest = MagicMock(spec=PromptModelManifest)
    artifact = PromptModelArtifact(
        manifest=manifest,
        system_text="You are a helpful assistant.",
        user_template="Hello {name}",
        examples=[{"input": "hi", "output": "hello"}],
        _artifact_path="/tmp/artifact",
    )

    assert artifact.manifest is manifest
    assert artifact.system_text == "You are a helpful assistant."
    assert artifact.user_template == "Hello {name}"
    assert artifact.examples == [{"input": "hi", "output": "hello"}]
    assert artifact._artifact_path == "/tmp/artifact"


from pathlib import Path
from unittest.mock import AsyncMock

from shared.ai.prompt_model import PromptModel


# ID: 055bd0e4-8ad6-456c-9b54-21463217d00a
def test_PromptModel(tmp_path: Path):
    prompts_root = tmp_path / "_prompts"
    artifact_dir = prompts_root / "docstring_writer"
    artifact_dir.mkdir(parents=True)

    (artifact_dir / "model.yaml").write_text(
        "id: docstring_writer\n"
        "version: '1.0'\n"
        "role: writer\n"
        "input:\n"
        "  required: [source_code]\n"
        "output:\n"
        "  format: raw_text\n"
        "  max_length: 500\n"
        "model:\n"
        "  preference: gpt\n"
        "  max_tokens: 128\n"
        "scope:\n"
        "  layers: []\n",
        encoding="utf-8",
    )
    (artifact_dir / "system.txt").write_text(
        "You are a docstring writer.", encoding="utf-8"
    )
    (artifact_dir / "user.txt").write_text(
        "Write docstring for:\n{source_code}", encoding="utf-8"
    )

    with patch("shared.ai.prompt_model.load_operational_config") as mock_cfg:
        mock_cfg.return_value.llm.default_max_tokens = 256
        model = PromptModel.load("docstring_writer", prompts_root=prompts_root)

    artifact = model._artifact
    assert artifact.manifest.id == "docstring_writer"
    assert artifact.system_text == "You are a docstring writer."
    assert artifact.user_template == "Write docstring for:\n{source_code}"

    client = MagicMock()
    client.make_request_with_system_async = AsyncMock(
        return_value="Generated docstring."
    )

    result = asyncio_run(
        model.invoke(
            {"source_code": "def foo():\n    pass\n"},
            client=client,
            user_id="test_user",
        )
    )

    assert result == "Generated docstring."
    client.make_request_with_system_async.assert_awaited_once()
    call_kwargs = client.make_request_with_system_async.await_args.kwargs
    assert call_kwargs["prompt"] == "Write docstring for:\ndef foo():\n    pass\n"
    assert call_kwargs["system_prompt"] == "You are a docstring writer."
    assert call_kwargs["user_id"] == "test_user"
    assert call_kwargs["max_tokens"] == 128
    assert call_kwargs["cognitive_role"] == "writer"


# ID: 99813c6f-fb39-4624-a9a6-9dbbbf026e62
def asyncio_run(coro):
    import asyncio

    return asyncio.get_event_loop().run_until_complete(coro)


import json


# ID: 2de38c15-7ae6-44cc-8cc5-1c1c7c0155a0
def test_PromptModel_load(tmp_path: Path) -> None:
    artifact_dir = tmp_path / "my_prompt"
    artifact_dir.mkdir(parents=True)

    (artifact_dir / "model.yaml").write_text("name: my_prompt\n", encoding="utf-8")
    (artifact_dir / "system.txt").write_text(
        "  You are a helpful assistant.  \n", encoding="utf-8"
    )
    (artifact_dir / "user.txt").write_text("Hello {name}", encoding="utf-8")
    (artifact_dir / "examples.json").write_text(
        json.dumps([{"input": "hi", "output": "hello"}]),
        encoding="utf-8",
    )

    fake_manifest = MagicMock()
    fake_manifest.adr_anchor = None
    fake_artifact = MagicMock()
    fake_artifact.manifest = fake_manifest

    with (
        patch(
            "shared.ai.prompt_model._resolve_artifact_dir",
            return_value=artifact_dir,
        ) as mock_resolve,
        patch.object(
            PromptModel, "_parse_manifest", return_value=fake_manifest
        ) as mock_parse,
        patch(
            "shared.ai.prompt_model.PromptModelArtifact",
            return_value=fake_artifact,
        ) as mock_artifact_cls,
    ):
        instance = PromptModel.load("my_prompt", prompts_root=tmp_path)

    mock_resolve.assert_called_once_with(tmp_path, "my_prompt")
    mock_parse.assert_called_once_with({"name": "my_prompt"}, "my_prompt")
    mock_artifact_cls.assert_called_once()
    kwargs = mock_artifact_cls.call_args.kwargs
    assert kwargs["manifest"] is fake_manifest
    assert kwargs["system_text"] == "You are a helpful assistant."
    assert kwargs["user_template"] == "Hello {name}"
    assert kwargs["examples"] == [{"input": "hi", "output": "hello"}]
    assert kwargs["_artifact_path"] == artifact_dir
    assert isinstance(instance, PromptModel)
    assert instance._artifact is fake_artifact


# ID: 49c2e27d-15b1-4c94-be70-0243b5415928
def test_PromptModel_manifest():
    from shared.ai.prompt_model import PromptModel

    model = PromptModel.__new__(PromptModel)
    model._artifact = MagicMock()
    model._artifact.manifest = MagicMock()

    result = model.manifest

    assert result is model._artifact.manifest


import pytest


@pytest.mark.asyncio
# ID: 90039d69-db8f-4285-b88c-bc45f1a20234
async def test_PromptModel_invoke():
    model = object.__new__(PromptModel)

    manifest = MagicMock()
    manifest.id = "test-model"
    manifest.role = "analyst"
    manifest.scope_layers = ["core"]
    manifest.model_max_tokens = 1024
    manifest.output_format = "text"
    manifest.output_contract = None

    artifact = MagicMock()
    artifact.manifest = manifest
    artifact.user_template = "Hello {name}"

    model._artifact = artifact
    model._validate_inputs = MagicMock(return_value=None)
    model._build_system_prompt = MagicMock(return_value="SYSTEM_PROMPT")
    model._build_response_format = MagicMock(return_value=None)
    model._validate_output = MagicMock(return_value="validated response")

    client = MagicMock()
    client.make_request_with_system_async = AsyncMock(return_value="raw response")

    result = await model.invoke(
        context={"name": "World"},
        client=client,
        user_id="tester",
        target_files=["src/app.py"],
    )

    assert result == "validated response"
    client.make_request_with_system_async.assert_awaited_once_with(
        prompt="Hello World",
        system_prompt="SYSTEM_PROMPT",
        user_id="tester",
        max_tokens=1024,
        response_format=None,
        cognitive_role="analyst",
    )
    model._validate_inputs.assert_called_once()
    model._validate_output.assert_called_once_with("raw response", manifest)
