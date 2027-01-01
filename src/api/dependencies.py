# src/api/dependencies.py

"""
API Layer Dependency Providers.

CONSTITUTIONAL NOTE: This file is explicitly excluded from
architecture.api.no_direct_database_access enforcement. It is the
ONLY sanctioned location in the API layer that may import database
session primitives directly. All routes must acquire sessions through
these providers — never by importing session_manager themselves.

It is also the sanctioned DI root for Body services the API needs
(architecture.api.no_body_bypass excludes this file): routes take them as
``*Dep`` parameters instead of importing Body themselves (ADR-049 D1 S6).

GOVERNOR GATE (ADR-132 D10.3 as amended, D10.9): ``require_governor`` passes
only for a caller on the API's Unix socket whose kernel-reported uid the
principal binding (/etc/core/principals.yaml) maps to principal.governor.
TCP carries no identity and never passes. A missing or untrustworthy
binding fails closed: nobody is governor. On a single-account installation
(``mode: solo`` in that root-owned file) the governor is the account CORE runs
as, and the recorded name says that an assistant on the account could have
acted (ADR-068 D4). Multi-tenant UAC (users, orgs,
API keys) lives in core-platform.
"""

from __future__ import annotations

import pwd
from collections.abc import AsyncGenerator, Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from api.serve import PEER_CRED_EXTENSION
from body.analyzers.scout_analyzer import ScoutAnalyzer
from body.introspection.drift_service import run_drift_analysis_async
from body.introspection.generate_capability_docs import (
    main as _generate_capability_docs,
)
from body.services.blackboard_service.blackboard_service import BlackboardService
from body.services.consequence_log_service import ConsequenceLogService
from body.services.order_story_service import OrderStoryService
from shared.infrastructure.database.session_manager import get_db_session, get_session
from shared.infrastructure.principal_binding import (
    GOVERNOR,
    PRODUCER,
    SOLO,
    load_principal_binding,
)
from shared.infrastructure.secrets_service import SecretsService
from shared.infrastructure.secrets_service import (
    get_secrets_service as _get_secrets_svc,
)


# ID: 5b9f734c-5a1c-4278-9853-b0b841b08510
async def get_api_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency that yields an async database session for route handlers."""
    async for session in get_db_session():
        yield session


# ID: 4b37e11c-2859-4e76-9d1b-e68c3050eed1
async def open_background_session() -> AsyncGenerator[AsyncSession, None]:
    """Open and yield an async database session for use outside the request lifecycle."""
    async with get_session() as session:
        yield session


@dataclass(frozen=True)
# ID: e4c361b1-f851-4885-979c-8a03ccd07d1e
class CallerPrincipal:
    """Who called, as the kernel and the principal binding say (ADR-132 D10).

    ``uid`` is None on TCP, which carries no identity. ``role`` is None when
    the uid is unbound or the binding is unavailable (``binding_error``).
    """

    uid: int | None
    account: str | None
    role: str | None
    binding_error: str | None = None
    solo: bool = False


# ID: d1aa4d9f-e173-4be9-a38a-07af629f5e2b
async def get_caller_principal(request: Request) -> CallerPrincipal:
    """Resolve the caller from the connection's kernel peer credentials."""
    extensions = request.scope.get("extensions") or {}
    peer_cred = extensions.get(PEER_CRED_EXTENSION)
    if peer_cred is None:
        return CallerPrincipal(uid=None, account=None, role=None)
    uid = int(peer_cred["uid"])
    try:
        account: str | None = pwd.getpwuid(uid).pw_name
    except KeyError:
        account = None
    binding = load_principal_binding()
    return CallerPrincipal(
        uid=uid,
        account=account,
        role=binding.role_for(uid),
        binding_error=binding.error,
        solo=binding.mode == SOLO,
    )


caller_principal = Depends(get_caller_principal)

SOLO_NOTE = "(solo mode: the owner, or an assistant using the same account)"


# ID: 51909dc3-f9ca-42fa-8ca2-82f51b2b5c62
async def get_governor(
    principal: CallerPrincipal = caller_principal,
) -> dict[str, str]:
    """The governor's identity, or 403 (ADR-132 D10.3 as amended).

    The returned ``sub`` is the OS account the kernel reported; routes stamp
    it as the actor (D10.4) and never take an actor from the request. In solo
    mode it also says what CORE cannot know: person and assistant share the
    account (ADR-068 D4, detects_not_prevents).
    """
    if principal.uid is None:
        raise HTTPException(
            status_code=403,
            detail=(
                "Governor acts are accepted only on CORE's Unix socket; TCP carries "
                "no identity. Set CORE_API_URL=unix:///run/core/api/api.sock on a "
                "host with separate accounts, or CORE_API_URL="
                "unix://<CORE checkout>/var/run/core-api.sock on an installation "
                "by install-core.sh."
            ),
        )
    if principal.role != GOVERNOR or principal.account is None:
        reason = principal.binding_error or (
            f"account {principal.account or principal.uid!s} is not bound to {GOVERNOR}"
        )
        raise HTTPException(status_code=403, detail=f"Not the governor: {reason}.")
    actor = principal.account
    if principal.solo:
        actor = f"{actor} {SOLO_NOTE}"
    return {"sub": actor, "principal": GOVERNOR}


require_governor = Depends(get_governor)

# Who may have CORE run code they hand it (external review F1).
CANDIDATE_CODE_ROLES: frozenset[str] = frozenset({GOVERNOR, PRODUCER})


# ID: daccba1b-8b1b-4324-9609-17346d28f56a
def require_identified_producer(principal: CallerPrincipal) -> str:
    """The caller's account when it is identified on a Unix socket and bound to
    the governor or a producer; otherwise 403 (external review F1).

    TCP carries no identity, so it never passes: any local account can reach
    127.0.0.1:8000.
    """
    if principal.uid is None:
        raise HTTPException(
            status_code=403,
            detail=(
                "Running a candidate's code is accepted only on CORE's Unix socket "
                "(CORE_API_URL=unix:///run/core/api-producer/api.sock for a "
                "producer); TCP carries no identity."
            ),
        )
    if principal.role not in CANDIDATE_CODE_ROLES or principal.account is None:
        reason = principal.binding_error or (
            f"account {principal.account or principal.uid!s} is bound to "
            f"{principal.role or 'no role'}"
        )
        raise HTTPException(
            status_code=403,
            detail=f"Not a producer or the governor: {reason}.",
        )
    return principal.account


# ID: 7854c52e-6493-402f-ba18-08ecdcf1fd2b
def get_consequence_log_service() -> ConsequenceLogService:
    """FastAPI dependency that provides a ConsequenceLogService instance."""
    return ConsequenceLogService()


ConsequenceLogDep = Annotated[
    ConsequenceLogService, Depends(get_consequence_log_service)
]


# ID: 0490f6aa-9dd5-4091-afa9-ce4181dff84a
def get_order_story_service() -> OrderStoryService:
    """FastAPI dependency that reads CORE's orders and their stories."""
    return OrderStoryService()


OrderStoryDep = Annotated[OrderStoryService, Depends(get_order_story_service)]


# ID: c33dd851-11fe-4f54-932e-d28096fe4563
def get_scout_analyzer() -> ScoutAnalyzer:
    """FastAPI dependency that provides the PARSE-phase ScoutAnalyzer."""
    return ScoutAnalyzer()


ScoutAnalyzerDep = Annotated[ScoutAnalyzer, Depends(get_scout_analyzer)]

DriftAnalysis = Callable[[], Awaitable[dict[str, Any]]]


# ID: a63c57c7-e5d4-4673-8437-32f9c40abf10
def get_drift_analysis() -> DriftAnalysis:
    """FastAPI dependency that provides the symbol-drift query (ADR-143 D3)."""
    return run_drift_analysis_async


DriftAnalysisDep = Annotated[DriftAnalysis, Depends(get_drift_analysis)]

CapabilityDocsGenerator = Callable[..., Awaitable[Any]]


# ID: 203436ea-62bc-4a91-90a4-572339e9ca9b
def get_capability_docs_generator() -> CapabilityDocsGenerator:
    """FastAPI dependency that provides the capability-reference generator."""
    return _generate_capability_docs


CapabilityDocsDep = Annotated[
    CapabilityDocsGenerator, Depends(get_capability_docs_generator)
]


# ID: 8d1ba106-fbed-41a1-8fe7-9452d612a29a
async def get_secrets_service_dep(
    session: AsyncSession = Depends(get_api_session),
) -> SecretsService:
    """FastAPI dependency that provides a SecretsService instance."""
    return await _get_secrets_svc(session)


FindingResolver = Callable[..., Awaitable[int]]


# ID: 9eacade5-4c6d-42ba-9a75-eb4c6e4572d5
def get_finding_resolver() -> FindingResolver:
    """FastAPI dependency that closes a finding delegated to a human."""
    return BlackboardService().resolve_indeterminate_entry


FindingResolverDep = Annotated[FindingResolver, Depends(get_finding_resolver)]


# ID: e66b7e95-1d7b-46e9-b047-87623121ada0
async def get_thesis_latest() -> dict[str, Any] | None:
    """FastAPI dependency: the thesis sensor's latest daily report, or None."""
    from body.services.thesis.record import daily_records

    records = await daily_records()
    return records[-1] if records else None


ThesisLatestDep = Annotated[dict[str, Any] | None, Depends(get_thesis_latest)]
