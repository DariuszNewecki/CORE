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
