# src/body/infrastructure/bootstrap.py

"""
System Bootstrap - CoreContext Initialization

CONSTITUTIONAL EXEMPTION:
This module is the 'Ignition Point'. It IS the infrastructure layer.
It MUST import 'settings' directly to wire the Dependency Injection container.
Once CoreContext is created here, all other layers receive configuration
via DI, complying with the constitution.
"""

from __future__ import annotations

from pathlib import Path

from body.atomic.executor import ActionExecutor
from body.infrastructure.storage.file_handler import FileHandler
from body.services.file_service import FileService
from shared.config import settings
from shared.context import CoreContext
from shared.infrastructure.context.service import ContextService
from shared.infrastructure.database.session_manager import get_session
from shared.infrastructure.git_service import GitService
from shared.infrastructure.knowledge.knowledge_service import KnowledgeService
from shared.models import PlannerConfig
from shared.path_resolver import PathResolver


# ID: 8247281f-a997-456c-8aac-f0d0e9b60d74
def build_context_service(repo_path: Path) -> ContextService:
    """
    Factory for ContextService, shared by every CoreContext: the CLI, the API
    and the daemon.

    CONSTITUTIONAL FIX:
    We no longer instantiate QdrantService or CognitiveService here.
    Instead, we pass None, and the ContextService (updated in Step 9)
     will pull the initialized versions from the registry JIT.
    """
    from body.services.service_registry import service_registry

    return ContextService(
        project_root=str(repo_path),
        session_factory=service_registry.session,
        qdrant_client=None,
        cognitive_service=None,
        brain_services_provider=service_registry,
    )


# ID: 140caea1-4d7b-4b80-ad31-80d0d2dc2a90
def create_core_context(service_registry) -> CoreContext:
    """
    Bootstrap CoreContext and prime the ServiceRegistry.
    """
    # 1. Prime the registry with the database primitive
    service_registry.prime(get_session)

    # 2. Configure infrastructure connections
    service_registry.configure(
        repo_path=settings.REPO_PATH,
        qdrant_url=settings.QDRANT_URL,
        qdrant_collection_name=settings.QDRANT_COLLECTION_NAME,
    )

    repo_path = settings.REPO_PATH

    # 3. Create PathResolver (The Map)
    path_resolver = PathResolver.from_repo(
        repo_root=repo_path,
        intent_root=settings.MIND,
    )

    # 4. Build the Context object
    core_context = CoreContext(
        registry=service_registry,
        settings=settings,
        git_service=GitService(repo_path),
        file_handler=FileHandler(str(repo_path)),
        file_service=FileService(repo_path),
        planner_config=PlannerConfig(),
        knowledge_service=KnowledgeService(repo_path),
    )

    # 5. Attach Resolver and Executor
    core_context.path_resolver = path_resolver
    core_context.action_executor = ActionExecutor(core_context)

    # 6. Attach the factories
    core_context.context_service_factory = build_context_service

    return core_context
