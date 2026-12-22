from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from shared.models.prompt_model import PromptModel


@pytest.mark.asyncio
# ID: a066e6af-7674-450f-bd63-a82ac4e1ea8d
async def test_PromptModel_invoke():
    manifest = MagicMock()
    manifest.model_max_tokens = 1024
    manifest.role = "assistant"

    model = PromptModel(
        manifest=manifest,
        system_prompt="You are helpful.",
        user_template="Hello {name}, welcome to {place}.",
    )

    client = MagicMock()
    client.make_request_with_system_async = AsyncMock(return_value="raw response")

    expected = "validated response"
    model._validate = MagicMock(return_value=expected)

    result = await model.invoke(client, {"name": "Alice", "place": "Wonderland"})

    assert result == expected
    client.make_request_with_system_async.assert_awaited_once_with(
        prompt="Hello Alice, welcome to Wonderland.",
        system_prompt="You are helpful.",
        max_tokens=1024,
        cognitive_role="assistant",
    )
    model._validate.assert_called_once_with("raw response")


from unittest.mock import patch


# ID: a5f98dbc-8fa5-42bc-8e94-03850ec9702c
def test_PromptModel_load(tmp_path):
    artifact_dir = tmp_path / "docstring_writer"
    artifact_dir.mkdir()
    (artifact_dir / "model.yaml").write_text(
        "id: docstring_writer\nrole: writer\nmax_tokens: 100\n", encoding="utf-8"
    )
    (artifact_dir / "system.txt").write_text(
        "You are a docstring writer.", encoding="utf-8"
    )
    (artifact_dir / "user.txt").write_text(
        "Write a docstring for: {code}", encoding="utf-8"
    )

    manifest = MagicMock()
    manifest.id = "docstring_writer"
    manifest.role = "writer"
    manifest.model_max_tokens = 100

    with (
        patch("shared.models.prompt_model.settings") as mock_settings,
        patch(
            "shared.models.prompt_model.yaml.safe_load",
            return_value={"id": "docstring_writer"},
        ),
        patch(
            "shared.models.prompt_model.PromptModelManifest.from_yaml",
            return_value=manifest,
        ),
    ):
        mock_settings.paths.prompts_dir = tmp_path
        result = PromptModel.load("docstring_writer")

    assert result.manifest is manifest
    assert result._system_prompt == "You are a docstring writer."
    assert result._user_template == "Write a docstring for: {code}"


# ID: 8e15db07-1199-4555-bb8d-99f16fbe996b
def test_PromptModel():
    manifest = MagicMock()
    manifest.id = "docstring_writer"
    manifest.role = "writer"
    manifest.model_max_tokens = 500
    manifest.output_max_length = 100
    manifest.output_must_contain = []
    manifest.output_must_not_contain = []
    manifest.success_criteria = ""

    model = PromptModel(
        manifest=manifest,
        system_prompt="You are a helpful assistant.",
        user_template="Hello {name}!",
    )

    assert model.manifest is manifest
    assert model._system_prompt == "You are a helpful assistant."
    assert model._user_template == "Hello {name}!"

    result = model._validate("short response")
    assert result == "short response"


import pytest

from shared.models.prompt_model import PromptModelValidationError


# ID: 897644a0-227d-4925-84a4-7db7a317464c
def test_PromptModelValidationError():
    error = PromptModelValidationError("output failed validation")
    assert isinstance(error, Exception)
    assert str(error) == "output failed validation"
    with pytest.raises(PromptModelValidationError) as exc_info:
        raise error
    assert str(exc_info.value) == "output failed validation"


from shared.models.prompt_model import PromptModelManifest


# ID: bea4f04a-8be4-44e0-826e-4f1eac24c222
def test_PromptModelManifest_from_yaml():
    data = {
        "id": "my_model",
        "role": "assistant",
        "model": {"max_tokens": 2048},
        "output": {
            "max_length": 512,
            "must_contain": ["foo"],
            "must_not_contain": ["bar"],
        },
        "success_criteria": "  must be helpful  ",
    }

    mock_llm = MagicMock(default_max_tokens=1024, default_max_length=256)
    mock_config = MagicMock(llm=mock_llm)

    with patch(
        "shared.models.prompt_model.load_operational_config",
        return_value=mock_config,
    ):
        manifest = PromptModelManifest.from_yaml(data)

    assert manifest.id == "my_model"
    assert manifest.role == "assistant"
    assert manifest.model_max_tokens == 2048
    assert manifest.output_max_length == 512
    assert manifest.output_must_contain == ["foo"]
    assert manifest.output_must_not_contain == ["bar"]
    assert manifest.success_criteria == "must be helpful"





# ID: 09d3f9d8-173d-4d75-9ffa-d2146160cf48
def test_PromptModelManifest():
    mock_llm_cfg = MagicMock()
    mock_llm_cfg.default_max_tokens = 4096
    mock_llm_cfg.default_max_length = 512

    mock_operational_config = MagicMock()
    mock_operational_config.llm = mock_llm_cfg

    yaml_data = {
        "id": "prompt-123",
        "role": "assistant",
        "model": {"max_tokens": 2048},
        "output": {
            "max_length": 256,
            "must_contain": ["foo", "bar"],
            "must_not_contain": ["baz"],
        },
        "success_criteria": "  must be polite  ",
    }

    with patch(
        "shared.models.prompt_model.load_operational_config",
        return_value=mock_operational_config,
    ):
        manifest = PromptModelManifest.from_yaml(yaml_data)

    assert manifest.id == "prompt-123"
    assert manifest.role == "assistant"
    assert manifest.model_max_tokens == 2048
    assert manifest.output_max_length == 256
    assert manifest.output_must_contain == ["foo", "bar"]
    assert manifest.output_must_not_contain == ["baz"]
    assert manifest.success_criteria == "must be polite"
