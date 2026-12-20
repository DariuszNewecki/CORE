# src/api/v1/inspect_routes.py

"""
Inspect API endpoints (ADR-057 Phase 3, D3, D5).

Every endpoint here is read-only — no resource tables, no background
tasks. Endpoints live under six top-level namespaces (`/status`,
`/decisions`, `/refusals`, `/analysis`, `/components`, `/search`) so the
API surface mirrors the CLI command groups one-to-one. All six routers
are mounted under the `Inspect` OpenAPI tag — `inspect` is the logical
namespace name, not a URL prefix (per ADR-053 D4 amendment 2026-05-18).

CONSTITUTIONAL:
- Session access via api.dependencies.get_api_session only.
- CoreContext is read from request.app.state.core_context.
- body.* repositories / mind.* engines / will.* services are reached
  through the will.governance.inspect_runner facade — no direct
  imports here (architecture.api.no_body_bypass).
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from email.utils import format_datetime

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies import get_api_session
from shared.context import CoreContext
from shared.logger import getLogger
from will.governance.inspect_runner import (
    get_analysis_bridges,
    get_analysis_command_tree,
    get_analysis_duplicates,
    get_analysis_test_targets,
    get_components_list,
    get_db_status,
    get_decisions,
    get_decisions_patterns,
    get_drift_status,
    get_health,
    get_refusals,
    get_refusals_stats,
    get_role_models,
    get_search_capabilities,
    get_search_commands,
    get_spend,
)


logger = getLogger(__name__)


# Each top-level namespace gets its own router. They are mounted together
# in api/main.py so the URL prefixes are preserved verbatim.
ROUTER_EXPOSURE = "user-facing"

# ADR-087 D4/D5: deprecation signal for GET /analysis/clusters and
# GET /analysis/common-knowledge. Neither ever had a backend -- the modules
# they imported never existed (f062c24c) -- so both always answered
# available=false. They keep that exact response until removal at /v2/.
ANALYSIS_STUBS_DEPRECATED_AT = datetime(2026, 10, 4, tzinfo=UTC)
ANALYSIS_STUBS_SUNSET_AT = datetime(2027, 4, 4, tzinfo=UTC)
# RFC 9745 Structured Field Date; RFC 8594 HTTP-date.
ANALYSIS_STUBS_DEPRECATION_HEADER = f"@{int(ANALYSIS_STUBS_DEPRECATED_AT.timestamp())}"
ANALYSIS_STUBS_SUNSET_HEADER = format_datetime(ANALYSIS_STUBS_SUNSET_AT, usegmt=True)


def _signal_deprecation(response: Response) -> None:
    response.headers["Deprecation"] = ANALYSIS_STUBS_DEPRECATION_HEADER
    response.headers["Sunset"] = ANALYSIS_STUBS_SUNSET_HEADER


status_router = APIRouter(prefix="/status")
decisions_router = APIRouter(prefix="/decisions")
refusals_router = APIRouter(prefix="/refusals")
analysis_router = APIRouter(prefix="/analysis")
components_router = APIRouter(prefix="/components")
search_router = APIRouter(prefix="/search")


# ---------- /status ------------------------------------------------------


@status_router.get(
    "/db",
    summary="Database connection + schema state",
    description=(
        "Read-only DB-state snapshot: connection liveness + schema "
        "introspection summary. F-34 (web dashboard) uses this for the "
        "worker-health surface."
    ),
)
# ID: 1c5d7e3f-4a6b-4c8d-9e0f-1a2b3c4d5e61
async def status_db(session: AsyncSession = Depends(get_api_session)) -> dict:
    """Return DB connection and schema state."""
    return await get_db_status(session)


@status_router.get(
    "/health",
    summary="Workers, blackboard and proposals at a glance (core status)",
    description=(
        "Read-only: workers with heartbeat ages and liveness, open blackboard "
        "entries by type and status, the oldest open finding, stuck signals "
        "(proposal.stuck_*, blackboard.entry_stale, worker.silent), live "
        "proposals, findings created vs resolved in the last 7 days, and the "
        "ten rules with the most findings abandoned in those days (created, "
        "distinct subjects, resolved, abandoned per rule). The same answer as "
        "the MCP tool core_status."
    ),
)
# ID: 8a827edf-0511-40a9-a50d-ca26b91709bc
async def status_health(session: AsyncSession = Depends(get_api_session)) -> dict:
    """Return the runtime health picture."""
    return await get_health(session)


@status_router.get(
    "/spend",
    summary="What CORE's LLM calls cost (ADR-172)",
    description=(
        "Read-only: LLM spend over the last `days` days from "
        "core.llm_exchange_log, in total, per UTC day, and per cognitive role "
        "and model (calls, tokens, USD, USD per call, calls without a price). "
        "core-admin runtime spend and the MCP tool core_status read this."
    ),
)
# ID: e4b7a2c9-3f18-4d6e-b05a-8c1d9f2e7a34
async def status_spend(
    days: int = Query(7, ge=1, le=366),
    session: AsyncSession = Depends(get_api_session),
) -> dict:
    """Return LLM spend for the last `days` days."""
    return await get_spend(session, days)


@status_router.get(
    "/models",
    summary="Which model each cognitive role calls",
    description=(
        "Read-only: per active cognitive role, the LLM resource CORE tries "
        "first (model, locality, endpoint as scheme://host:port), whether an "
        "assignment or capability scoring chose it, and the fallbacks in "
        "order, under system_config.operating_mode. Computed with the "
        "selection used at call time. core-admin runtime models reads this."
    ),
)
# ID: 35aa67a3-4c5d-4ff6-a866-1c6e5c3216d2
async def status_models(session: AsyncSession = Depends(get_api_session)) -> dict:
    """Return the role-to-model picture."""
    return await get_role_models(session)


@status_router.get(
    "/drift",
    summary="Knowledge-graph drift snapshot",
    description=(
        "Return a consolidated drift snapshot for symbols and/or vectors. "
        "`scope=symbols` and `scope=vectors` filter to one axis; "
        "`scope=all` (default) returns both. F-20 (convergence dashboard) "
        "consumes this to render real-time drift state alongside the "
        "convergence trajectory."
    ),
)
# ID: 7f99e646-7284-494f-8083-27f360cdf3b4
async def status_drift(
    request: Request,
    scope: str = Query(default="all"),
) -> dict:
    """Return consolidated drift snapshot for symbols and/or vectors."""
    core_context: CoreContext = request.app.state.core_context
    return await get_drift_status(core_context, scope=scope)


# ---------- /decisions ---------------------------------------------------


@decisions_router.get(
    "",
    summary="Recent decision traces",
    description=(
        "Return recent constitutional decision traces with optional filters: "
        "`session_id` scopes to one session; `agent` filters to a specific "
        "actor; `pattern` filters to a named decision pattern. `limit` "
        "defaults to 50 (max 500). Empty filters return the global "
        "newest-first stream."
    ),
)
# ID: 56a8b872-4add-4310-8cfe-822239657a0b
async def decisions_list(
    session_id: str | None = Query(default=None),
    agent: str | None = Query(default=None),
    pattern: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    after: str | None = Query(
        default=None, description="Keyset cursor from a previous response."
    ),
) -> dict:
    """Return recent decision traces with optional filters."""
    return await get_decisions(
        session_id=session_id,
        agent=agent,
        pattern=pattern,
        limit=limit,
        after_cursor=after,
    )


@decisions_router.get(
    "/patterns",
    summary="Decision-pattern statistics",
    description=(
        "Return aggregate pattern classification statistics across a "
        "lookback window. `days` defaults to 7 (max 365). The response "
        "shape mirrors the CLI's `inspect decisions patterns` output."
    ),
)
# ID: f9c53cc8-0828-49bb-ac31-b168a0aaf6a6
async def decisions_patterns(
    days: int = Query(default=7, ge=1, le=365),
) -> dict:
    """Return pattern classification stats across the lookback window."""
    return await get_decisions_patterns(days=days)


# ---------- /refusals ----------------------------------------------------


@refusals_router.get(
    "",
    summary="Recent constitutional refusals",
    description=(
        "Return recent constitutional refusal records (RefusalResult "
        "outcomes from components that declined to proceed). Optional "
        "filters: `type` narrows to one RefusalResult category "
        "(extraction_failed / low_confidence / boundary_violation / "
        "quality_threshold); `session` scopes to one session. F-34 "
        "renders these in the governance-trail view."
    ),
)
# ID: 7521c831-a74f-45b7-a40f-9a8b0d3fdb3e
async def refusals_list(
    refusal_type: str | None = Query(default=None, alias="type"),
    session_id: str | None = Query(default=None, alias="session"),
    limit: int = Query(default=50, ge=1, le=500),
) -> dict:
    """Return recent constitutional refusal records."""
    return await get_refusals(
        refusal_type=refusal_type,
        session_id=session_id,
        limit=limit,
    )


@refusals_router.get(
    "/stats",
    summary="Refusal statistics by type",
    description=(
        "Return refusal statistics grouped by RefusalResult type across "
        "a lookback window. `days` defaults to 7 (max 365)."
    ),
)
# ID: 128690c2-550d-4615-96bc-37048296c035
async def refusals_stats(
    days: int = Query(default=7, ge=1, le=365),
) -> dict:
    """Return refusal statistics grouped by type."""
    return await get_refusals_stats(days=days)


# ---------- /analysis ----------------------------------------------------


@analysis_router.get(
    "/bridges",
    summary="Declared architecture bridge points",
    description=(
        "Return constitutionally-declared data-flow crossings from "
        ".intent/architecture/bridges/*.yaml. Optional `consuming` query "
        "filters to bridges whose consuming_types include that string "
        "(e.g. AuditFinding, Proposal)."
    ),
)
# ID: 41ca9d41-42e9-4ceb-8bc8-06b1d0423f8d
async def analysis_bridges(
    consuming: str | None = Query(default=None),
) -> dict:
    """Return declared architecture bridge points."""
    return get_analysis_bridges(consuming=consuming)


@analysis_router.get(
    "/clusters",
    summary="Semantic capability clusters (deprecated)",
    description=(
        "Deprecated (ADR-087 D4): never had a backend and always returns "
        "`available: false` with an empty `clusters` list. Sunset "
        "2027-04-04; removed at /v2/. `limit` is accepted (max 200, "
        "default 25) and ignored."
    ),
    deprecated=True,
)
# ID: e7457ab4-e2d4-4400-91b6-4e9d17a3f8a7
async def analysis_clusters(
    response: Response,
    limit: int = Query(default=25, ge=1, le=200),
) -> dict:
    """Deprecated stub: always unavailable (ADR-087 D4)."""
    _signal_deprecation(response)
    return {"available": False, "clusters": []}


@analysis_router.get(
    "/duplicates",
    summary="Semantic code-duplication candidates",
    description=(
        "Return symbol pairs whose semantic similarity exceeds `threshold` "
        "(0.0-1.0, default 0.85). Used to surface DRY-violation "
        "candidates across the codebase."
    ),
)
# ID: 5231d192-99e4-4b91-9d70-cfd3926e7031
async def analysis_duplicates(
    request: Request,
    threshold: float = Query(default=0.85, ge=0.0, le=1.0),
) -> dict:
    """Return semantic code duplication candidates."""
    core_context: CoreContext = request.app.state.core_context
    return await get_analysis_duplicates(core_context, threshold=threshold)


@analysis_router.get(
    "/common-knowledge",
    summary="DRY-violation candidates (deprecated)",
    description=(
        "Deprecated (ADR-087 D4): never had a backend and always returns "
        "`available: false` with an empty `candidates` list. Use "
        "/analysis/duplicates. Sunset 2027-04-04; removed at /v2/. "
        "`limit` is accepted (max 200, default 25) and ignored."
    ),
    deprecated=True,
)
# ID: 419495cb-a5f2-482b-aa25-375dcf729f67
async def analysis_common_knowledge(
    response: Response,
    limit: int = Query(default=25, ge=1, le=200),
) -> dict:
    """Deprecated stub: always unavailable (ADR-087 D4)."""
    _signal_deprecation(response)
    return {"available": False, "candidates": []}


@analysis_router.get(
    "/command-tree",
    summary="CLI command hierarchy",
    description=(
        "Return the introspected CLI command tree as a structured "
        "projection — sidecar UIs render this as a discoverable command "
        "palette."
    ),
)
# ID: 0f4a6b2c-3d5e-4f7a-8b9c-0d1e2f3a4bf0
async def analysis_command_tree() -> dict:
    """Return the introspected CLI command hierarchy."""
    # The first call imports the whole CLI; keep it off the API event loop.
    return await asyncio.to_thread(get_analysis_command_tree)


@analysis_router.get(
    "/test-targets",
    summary="Test-target classification (SIMPLE vs COMPLEX)",
    description=(
        "Return the test-coverage target classification (SIMPLE / COMPLEX) "
        "for in-scope source files. Used by test-generation flows to pick "
        "candidates and by F-45 dashboards to render coverage gaps."
    ),
)
# ID: 1a5b7c3d-4e6f-4a8b-9c0d-1e2f3a4b5ce1
async def analysis_test_targets(request: Request) -> dict:
    """Return SIMPLE / COMPLEX classification for in-scope source files."""
    core_context: CoreContext = request.app.state.core_context
    # CPU-bound scan of src/ (seconds); keep it off the API event loop.
    return await asyncio.to_thread(get_analysis_test_targets, core_context)


# ---------- /components --------------------------------------------------


@components_router.get(
    "",
    summary="Registered component inventory",
    description=(
        "Return the registered V2 component inventory across the "
        "Mind/Body/Will layers. Optional `type` query filters to one "
        "component class (e.g. `analyzer`, `evaluator`, `strategist`). "
        "F-34 dashboards use this to render the component health surface."
    ),
)
# ID: 3b094d1e-e473-4044-9f46-16f6870f3946
async def components_list(
    filter_type: str | None = Query(default=None, alias="type"),
) -> dict:
    """Return the registered V2 component inventory across Mind/Body/Will."""
    return get_components_list(filter_type=filter_type)


# ---------- /search ------------------------------------------------------


@search_router.get(
    "/capabilities",
    summary="Semantic capability search",
    description=(
        "Semantic search across the capability registry via the Will "
        "cognitive service. `q` is the query (min length 1, required). "
        "`limit` caps results (default 10, max 200). Returns capabilities "
        "ranked by semantic similarity to the query."
    ),
)
# ID: 08ac8c57-ef92-4142-bf90-ba57bb0c6ce4
async def search_capabilities(
    request: Request,
    q: str = Query(..., min_length=1),
    limit: int = Query(default=10, ge=1, le=200),
) -> dict:
    """Semantic capability search via the Will cognitive service."""
    core_context: CoreContext = request.app.state.core_context
    return await get_search_capabilities(core_context, q=q, limit=limit)


@search_router.get(
    "/commands",
    summary="CLI command search",
    description=(
        "Fuzzy substring search over the CLI command registry (ADR-057 D5). "
        "`q` is the search string (min length 1, required). `limit` caps "
        "results (default 25, max 200)."
    ),
)
# ID: 5c26c235-e80d-4da5-a942-f027fa7a087a
async def search_commands(
    q: str = Query(..., min_length=1),
    limit: int = Query(default=25, ge=1, le=200),
    session: AsyncSession = Depends(get_api_session),
) -> dict:
    """Fuzzy substring search over the CLI command registry (ADR-057 D5)."""
    return await get_search_commands(session, q=q, limit=limit)
