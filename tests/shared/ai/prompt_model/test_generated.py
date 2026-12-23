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
