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
