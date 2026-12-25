from __future__ import annotations

from unittest.mock import MagicMock, patch


# ID: 94ed5c81-4312-4a5e-96b8-e4c61ba8dd23
def test_ContextService():
    from shared.infrastructure.context.service import ContextService

    qdrant_client = MagicMock()
    cognitive_service = MagicMock()

    with patch("shared.infrastructure.context.service.ContextCache") as mock_cache_cls:
        mock_cache_cls.return_value = MagicMock()

        service = ContextService(
            qdrant_client=qdrant_client,
            cognitive_service=cognitive_service,
            config={"cache_dir": "work/context_cache"},
            project_root=".",
        )

        assert service._qdrant_client is qdrant_client
        assert service._cognitive_service is cognitive_service
        assert service.config == {"cache_dir": "work/context_cache"}
        assert service.validator is not None
        assert service.redactor is not None
        assert service.cache is mock_cache_cls.return_value
        assert service.database is not None
        assert service.ast_provider is not None


from unittest.mock import AsyncMock


# ID: ff54b433-a3a5-4f5f-b9b1-1fb77f27c636
async def test_ContextService_build(tmp_path):
    from shared.infrastructure.context.models import ContextBuildRequest, ContextPacket
    from shared.infrastructure.context.service import ContextService

    service = ContextService(config={"cache_dir": str(tmp_path / "context_cache")})

    request = MagicMock(spec=ContextBuildRequest)
    request.cache_key = "test-key"

    # Async helper dependency
    service._ensure_brain_services = AsyncMock()

    # Cache miss path
    service.cache = MagicMock()
    service.cache.get.return_value = None
    service.cache.set = MagicMock()

    packet = MagicMock(spec=ContextPacket)

    # Builder returns a packet and its model_dump-friendly payload
    builder = MagicMock()
    builder.build = AsyncMock(return_value=packet)
    service._build_context_builder = MagicMock(return_value=builder)

    # Validation succeeds
    validation_result = MagicMock()
    validation_result.ok = True
    validation_result.validated_data = {"content": "hello"}
    service.validator = MagicMock()
    service.validator.validate = MagicMock(return_value=validation_result)

    # Redaction returns a dict payload
    service.redactor = MagicMock()
    service.redactor.redact = MagicMock(return_value={"content": "redacted"})

    # Cache key computation and payload->packet conversion
    service._compute_request_cache_key = MagicMock(return_value="test-key")
    service._payload_to_packet = MagicMock(return_value=packet)

    with patch(
        "shared.infrastructure.context.service.ContextSerializer"
    ) as mock_serializer:
        mock_serializer.compute_packet_hash = MagicMock(return_value="abc123")

        result = await service.build(request, use_cache=True)

    assert result is packet
    service._ensure_brain_services.assert_awaited_once()
    builder.build.assert_awaited_once_with(request)
    service.validator.validate.assert_called_once_with(packet)
    service.redactor.redact.assert_called_once_with({"content": "hello"})
    service.cache.get.assert_called_once_with("test-key")
    service.cache.set.assert_called_once()
    service._payload_to_packet.assert_called_once()


from shared.infrastructure.context.service import ContextService


# ID: a0b29af7-9890-4990-b469-eaef8614029f
async def test_ContextService_build_for_task(tmp_path):
    cache_dir = tmp_path / "context_cache"
    service = ContextService(
        qdrant_client=None,
        cognitive_service=None,
        config={"cache_dir": str(cache_dir)},
        project_root=str(tmp_path),
        session_factory=None,
        workspace=None,
        brain_services_provider=None,
        file_handler=None,
    )

    fake_packet = MagicMock()
    fake_packet.evidence = [{"id": "ev1"}, {"id": "ev2"}]
    fake_packet.provenance = {"source": "test"}
    fake_packet.header = {"version": 1}

    service.build = AsyncMock(return_value=fake_packet)

    task_spec = {
        "task_id": "T-1",
        "task_type": "code_generation",
        "target_file": "src/app.py",
        "target_symbol": "App.run",
        "summary": "Implement run method",
        "scope": {"include": ["src/app.py", "src/util.py"], "traversal_depth": 2},
        "constraints": {"max_tokens": 1000, "max_items": 10},
    }

    with (
        patch(
            "shared.infrastructure.context.service.resolve_phase",
            return_value="implementation",
        ),
        patch(
            "shared.infrastructure.context.service.ContextBuildRequest"
        ) as mock_request_cls,
    ):
        mock_request_cls.return_value = MagicMock(name="ContextBuildRequest")
        result = await service.build_for_task(task_spec, use_cache=True)

    service.build.assert_awaited_once()
    request = mock_request_cls.call_args.kwargs
    assert request["goal"] == "Implement run method"
    assert request["target_files"] == ["src/app.py", "src/util.py"]
    assert request["target_symbols"] == ["App.run"]

    assert result["context"] == [{"id": "ev1"}, {"id": "ev2"}]
    assert result["provenance"] == {"source": "test"}
    assert result["header"] == {"version": 1}
