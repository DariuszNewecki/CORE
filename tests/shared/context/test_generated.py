from __future__ import annotations

from unittest.mock import MagicMock

from shared.context import CoreContext


# ID: 92f08576-52e7-4013-9f2d-f19bee4aa7b3
def test_CoreContext():
    git_service = MagicMock()
    knowledge_service = MagicMock()
    file_handler = MagicMock()
    file_service = MagicMock()
    registry = MagicMock()

    factory = MagicMock(return_value="context-service-instance")

    ctx = CoreContext(
        registry=registry,
        git_service=git_service,
        knowledge_service=knowledge_service,
        file_handler=file_handler,
        file_service=file_service,
        context_service_factory=factory,
    )

    # Mandatory services are retained as provided
    assert ctx.registry is registry
    assert ctx.git_service is git_service
    assert ctx.knowledge_service is knowledge_service
    assert ctx.file_handler is file_handler
    assert ctx.file_service is file_service

    # Optional services default to None / False
    assert ctx.cognitive_service is None
    assert ctx.auditor_context is None
    assert ctx.qdrant_service is None
    assert ctx.planner_config is None
    assert ctx.target_binding is None
    assert ctx.path_resolver is None
    assert ctx.action_executor is None
    assert ctx.debug is False
    assert ctx.verbose is False

    # Shared filesystem cache is freshly created per context
    assert ctx.file_content_cache == {}
    ctx.file_content_cache["a.py"] = "print(1)"
    assert ctx.file_content_cache["a.py"] == "print(1)"

    # context_service is lazily created once via the configured factory
    service = ctx.context_service
    assert service == "context-service-instance"
    assert ctx.context_service is service
    factory.assert_called_once_with(git_service.repo_path)

    # db_available reflects whether a DATABASE_URL is configured
    assert ctx.db_available == bool(ctx.settings.DATABASE_URL)


from unittest.mock import patch


# ID: 8553b0ad-f37d-4bd0-94e4-e09e984ff4a7
def test_CoreContext_db_available():
    with patch("shared.context.settings") as mock_settings:
        mock_settings.DATABASE_URL = "postgresql://user:pass@localhost/db"
        ctx = object.__new__(CoreContext)
        assert CoreContext.db_available.fget(ctx) is True


# ID: 74bb9e7a-091d-4dda-8c3e-055d725bbe89
def test_CoreContext_context_service():
    from shared.context import CoreContext

    ctx = object.__new__(CoreContext)
    sentinel = object()
    ctx._context_service = None
    ctx.git_service = MagicMock()
    ctx.context_service_factory = MagicMock(return_value=sentinel)

    result = ctx.context_service

    assert result is sentinel
    ctx.context_service_factory.assert_called_once_with(ctx.git_service.repo_path)

    result2 = ctx.context_service
    assert result2 is sentinel
    ctx.context_service_factory.assert_called_once()
