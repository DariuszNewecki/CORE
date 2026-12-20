# src/will/governance/inspect_runner.py

"""
Inspect runner facade — Will-layer entry point for the /inspect family
of read-only APIs (ADR-057 D3, D5).

Every endpoint in this module is a read-only projection of existing data
(repositories, blackboard, decision traces, DB connection state, component
registries, semantic capability index). No resource table. No background
tasks.

Surface groups:
* `/status/*`      — DB and drift status
* `/decisions`     — DecisionTraceRepository projection
* `/refusals`      — RefusalRepository projection
* `/analysis/*`    — duplicates / command-tree / test targets (clusters and common-knowledge are
                    deprecated stubs in api/v1/inspect_routes.py; ADR-087 D4)
* `/components`    — V2 component inventory across Mind/Body/Will (ADR-057 D5)
* `/search/*`      — semantic capability search via Will cognitive service (ADR-057 D5)

For Phase 3 every helper here returns a JSON-safe dict suitable for
direct response serialisation by the route handler.
"""

from __future__ import annotations

from typing import Any, cast

from sqlalchemy import text

from body.infrastructure.repositories.decision_trace_repository import (
    DecisionTraceRepository,
)
from body.infrastructure.repositories.refusal_repository import RefusalRepository
from shared.context import CoreContext
from shared.logger import getLogger


__all__ = [
    "get_analysis_bridges",
    "get_analysis_command_tree",
    "get_analysis_duplicates",
    "get_analysis_test_targets",
    "get_components_list",
    "get_db_status",
    "get_decisions",
    "get_decisions_patterns",
    "get_drift_status",
    "get_refusals",
    "get_refusals_stats",
    "get_search_capabilities",
    "get_search_commands",
    "get_spend",
]


COMPONENT_PACKAGES: dict[str, str] = {
    "Interpreters": "will.interpreters",
    "Analyzers": "body.analyzers",
    "Strategists": "will.strategists",
    "Evaluators": "body.evaluators",
    "Deciders": "will.deciders",
}


logger = getLogger(__name__)


# ---------- /status -------------------------------------------------------


_OPEN = "status NOT IN ('resolved', 'abandoned')"
# The rule a finding belongs to: the rule id of an audit violation
# (audit.violation::<rule>::<file>), otherwise the subject's first segment.
_RULE_OF_SUBJECT = (
    "CASE WHEN subject LIKE 'audit.violation::%' THEN split_part(subject, '::', 2) "
    "ELSE split_part(subject, '::', 1) END"
)
_WEEK = "now() - interval '7 days'"
# Telemetry samples are not findings (#1107, #1114): left out of the 7-day
# counts as the thesis leaves them out. :t is telemetry_patterns().
_TELEMETRY = "subject LIKE ANY(CAST(:t AS text[]))"
_STUCK_SUBJECTS = (
    "subject LIKE 'proposal.stuck%' OR subject LIKE 'proposal.repeated_failure::%' "
    "OR subject LIKE 'blackboard.entry_stale::%' OR subject LIKE 'worker.silent::%'"
)


# The 7-day finding counts of ``core status`` (#1114): the rolling 7 days
# before now (``>``), telemetry left out; resolved by resolved_at, abandoned
# by updated_at. The thesis counts the same way over 30 days from a midnight
# (body.services.thesis.measure.convergence_counts).
LAST_7_DAYS_SQL = (
    f"SELECT count(*) FILTER (WHERE created_at > {_WEEK} AND NOT {_TELEMETRY}), "
    f"count(*) FILTER (WHERE status = 'resolved' AND resolved_at > {_WEEK} "
    f"AND NOT {_TELEMETRY}), "
    f"count(*) FILTER (WHERE status = 'abandoned' AND updated_at > {_WEEK} "
    f"AND NOT {_TELEMETRY}), "
    f"count(*) FILTER (WHERE created_at > {_WEEK} AND {_TELEMETRY}) "
    "FROM core.blackboard_entries WHERE entry_type = 'finding'"
)


# ID: 6a9260d7-49db-4717-9219-5ded2910da83
async def get_health(session: Any) -> dict:
    """One read-only health picture (``core status``): workers with real
    heartbeat ages, blackboard counts, the oldest open finding, stuck
    signals, live proposals, findings created vs resolved in 7 days, and
    the ten rules with the most findings abandoned in those 7 days.

    Each part fails on its own: an ``error`` in that part, the rest still
    answers. Nothing is written.
    """
    from will.governance.daemon_runner import get_status

    health: dict[str, Any] = {"workers": await get_status(None)}

    async def _part(name: str, sql: str, shape, params: dict | None = None) -> None:
        try:
            # A savepoint per part: one failed query must not abort the
            # transaction the other parts read in.
            async with session.begin_nested():
                rows = (await session.execute(text(sql), params or {})).fetchall()
            health[name] = shape(rows)
        except Exception as exc:
            health[name] = {"error": f"{type(exc).__name__}: {exc}"}

    await _part(
        "blackboard",
        "SELECT entry_type, status, count(*) FROM core.blackboard_entries "
        f"WHERE {_OPEN} GROUP BY 1, 2 ORDER BY 1, 2",
        lambda rows: [
            {"entry_type": r[0], "status": r[1], "count": r[2]} for r in rows
        ],
    )
    await _part(
        "oldest_open_finding",
        "SELECT subject, created_at, EXTRACT(EPOCH FROM (now() - created_at))::int "
        "FROM core.blackboard_entries WHERE entry_type = 'finding' AND status = 'open' "
        "ORDER BY created_at LIMIT 1",
        lambda rows: (
            {
                "subject": rows[0][0],
                "created_at": rows[0][1].isoformat(),
                "age_sec": rows[0][2],
            }
            if rows
            else None
        ),
    )
    await _part(
        "stuck",
        "SELECT split_part(subject, '::', 1), count(*), "
        "EXTRACT(EPOCH FROM (now() - min(created_at)))::int "
        f"FROM core.blackboard_entries WHERE entry_type = 'finding' AND {_OPEN} "
        f"AND ({_STUCK_SUBJECTS}) GROUP BY 1 ORDER BY 1",
        lambda rows: [
            {"signal": r[0], "open": r[1], "oldest_age_sec": r[2]} for r in rows
        ],
    )
    await _part(
        "proposals",
        "SELECT status, count(*), EXTRACT(EPOCH FROM (now() - min(created_at)))::int "
        "FROM core.autonomous_proposals "
        "WHERE status IN ('pending', 'approved', 'executing', 'finalizing') "
        "GROUP BY 1 ORDER BY 1",
        lambda rows: [
            {"status": r[0], "count": r[1], "oldest_age_sec": r[2]} for r in rows
        ],
    )
    telemetry = {"t": telemetry_patterns()}
    await _part(
        "last_7_days",
        LAST_7_DAYS_SQL,
        lambda rows: {
            "findings_created": rows[0][0],
            "findings_resolved": rows[0][1],
            "findings_abandoned": rows[0][2],
            "telemetry_excluded": rows[0][3],
        },
        telemetry,
    )
    # Per rule: a rule that keeps re-creating findings on the same subjects
    # shows many created per subject and many abandoned.
    await _part(
        "last_7_days_by_rule",
        f"SELECT {_RULE_OF_SUBJECT}, "
        f"count(*) FILTER (WHERE created_at > {_WEEK}), "
        f"count(DISTINCT subject) FILTER (WHERE created_at > {_WEEK}), "
        f"count(*) FILTER (WHERE status = 'resolved' AND resolved_at > {_WEEK}), "
        f"count(*) FILTER (WHERE status = 'abandoned' AND updated_at > {_WEEK}) "
        "FROM core.blackboard_entries WHERE entry_type = 'finding' "
        f"AND NOT {_TELEMETRY} "
        f"AND (created_at > {_WEEK} OR updated_at > {_WEEK} OR resolved_at > {_WEEK}) "
        "GROUP BY 1 ORDER BY 5 DESC, 2 DESC, 1 LIMIT 10",
        lambda rows: [
            {
                "rule": r[0],
                "findings_created": r[1],
                "subjects_created": r[2],
                "findings_resolved": r[3],
                "findings_abandoned": r[4],
            }
            for r in rows
        ],
        telemetry,
    )
    return health


# ID: 2038216f-b46c-4622-bf47-05551cd0fa77
def telemetry_patterns() -> list[str]:
    """LIKE patterns for telemetry subjects, from the operational config."""
    from body.services.thesis.measure import telemetry_like_patterns as patterns
    from shared.infrastructure.intent.operational_config import (
        load_operational_config,
    )

    return patterns(
        tuple(load_operational_config().blackboard.telemetry_subject_prefixes)
    )


def _endpoint(api_url: str | None) -> str | None:
    """Scheme, host and port of *api_url*; credentials, path and query dropped."""
    if not api_url:
        return None
    from urllib.parse import urlsplit

    parts = urlsplit(api_url)
    if not parts.hostname:
        return None
    port = f":{parts.port}" if parts.port else ""
    return f"{parts.scheme}://{parts.hostname}{port}"


# ID: 8c3cd805-62dd-46f9-8759-bc9cb22a8154
async def get_role_models(session: Any) -> dict:
    """Which model each cognitive role calls, and where it runs.

    Computed with the same selection CORE uses at call time
    (``ResourceSelector.select_resources_for_role`` over the available
    resources, the role assignments and ``system_config.operating_mode``):
    ``resource`` is the one tried first, ``fallbacks`` the rest in order.
    ``selected_by`` says whether an active priority-1 assignment chose it
    or capability scoring did. The endpoint is scheme, host and port only.
    Nothing is written.
    """
    from body.services.mind_state_service import MindStateService
    from will.agents.resource_selector import ResourceSelector

    state = MindStateService(session)
    resources = await state.get_llm_resources()
    roles = await state.get_cognitive_roles()
    assignments = await state.get_role_resource_assignments()
    system_config = await state.get_system_config()
    mode = system_config.operating_mode if system_config else ""
    assigned = {
        a.role: a.resource for a in assignments if a.priority == 1 and a.is_active
    }
    rows = []
    for role in sorted(roles, key=lambda r: r.role):
        if not role.is_active:
            continue
        chain = ResourceSelector.select_resources_for_role(
            role.role, roles, resources, assignments, system_operating_mode=mode
        )
        first = chain[0] if chain else None
        rows.append(
            {
                "role": role.role,
                "resource": first.name if first else None,
                "model": first.model_name if first else None,
                "locality": first.locality if first else None,
                "endpoint": _endpoint(first.api_url) if first else None,
                "selected_by": (
                    None
                    if first is None
                    else "assignment"
                    if assigned.get(role.role) == first.name
                    else "capability"
                ),
                "assigned": assigned.get(role.role),
                "fallbacks": [r.name for r in chain[1:]],
            }
        )
    return {"operating_mode": mode, "roles": rows}


# ID: 5c2e8f41-9b6d-4a37-8e1f-0d4a7b3c6e92
async def get_spend(session: Any, days: int = 7) -> dict:
    """What CORE's LLM calls cost (ADR-172): totals, per UTC day, and per
    role and model, from ``core.llm_exchange_log.cost_estimate``.

    ``unpriced`` counts calls logged without a cost; the spend figures
    exclude them, so a non-zero count means the totals are a floor.
    Nothing is written.
    """
    params = {"days": days}
    by_role = (
        await session.execute(
            text(
                "SELECT cognitive_role, model_snapshot, count(*), "
                "coalesce(sum(prompt_tokens), 0), coalesce(sum(completion_tokens), 0), "
                "coalesce(sum(cost_estimate), 0), "
                "count(*) FILTER (WHERE cost_estimate IS NULL) "
                "FROM core.llm_exchange_log "
                "WHERE ts > now() - make_interval(days => :days) "
                "GROUP BY 1, 2 ORDER BY 6 DESC, 3 DESC"
            ),
            params,
        )
    ).fetchall()
    by_day = (
        await session.execute(
            text(
                "SELECT (ts AT TIME ZONE 'UTC')::date, count(*), "
                "coalesce(sum(cost_estimate), 0), "
                "count(*) FILTER (WHERE cost_estimate IS NULL) "
                "FROM core.llm_exchange_log "
                "WHERE ts > now() - make_interval(days => :days) "
                "GROUP BY 1 ORDER BY 1 DESC"
            ),
            params,
        )
    ).fetchall()
    roles = [
        {
            "role": r[0],
            "model": r[1],
            "calls": r[2],
            "prompt_tokens": r[3],
            "completion_tokens": r[4],
            "usd": float(r[5]),
            "usd_per_call": float(r[5]) / r[2] if r[2] else 0.0,
            "unpriced": r[6],
        }
        for r in by_role
    ]
    return {
        "days": days,
        "usd": sum(r["usd"] for r in roles),
        "calls": sum(r["calls"] for r in roles),
        "unpriced": sum(r["unpriced"] for r in roles),
        "by_day": [
            {
                "day": d[0].isoformat(),
                "calls": d[1],
                "usd": float(d[2]),
                "unpriced": d[3],
            }
            for d in by_day
        ],
        "by_role_model": roles,
    }


# ID: 1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d
async def get_db_status(session: Any) -> dict:
    """Probe DB connectivity and migration head.

    Returns connection status and the current schema version (read from
    a probe SELECT). Failures are swallowed and surfaced via `ok=False`
    plus an `error` field so the route still returns a 200.
    """
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:
        return {
            "ok": False,
            "connected": False,
            "error": f"{type(exc).__name__}: {exc}",
        }

    try:
        result = await session.execute(
            text(
                "SELECT count(*) FROM information_schema.tables "
                "WHERE table_schema = 'core'"
            )
        )
        table_count = int(result.scalar_one())
    except Exception as exc:
        return {
            "ok": True,
            "connected": True,
            "core_schema_tables": None,
            "warning": f"{type(exc).__name__}: {exc}",
        }

    return {
        "ok": True,
        "connected": True,
        "core_schema_tables": table_count,
    }


# ID: 2b3c4d5e-6f7a-4b8c-9d0e-1f2a3b4c5d6e
async def get_drift_status(context: CoreContext, *, scope: str = "all") -> dict:
    """Return a consolidated drift snapshot.

    `scope` is a free-form filter ('symbols' | 'vectors' | 'guard' | 'all').
    For Phase 3 each branch returns a thin summary; the deeper drift
    diagnostics live in mind.* and are exposed through a follow-up
    issue if richer reporting is needed before CLI cutover.
    """
    summary: dict[str, Any] = {"scope": scope}

    if scope in ("symbols", "all"):
        try:
            from body.introspection.drift_service import run_drift_analysis_async

            summary["symbols"] = await run_drift_analysis_async()
        except Exception as exc:
            summary["symbols"] = {"available": False, "error": str(exc)}

    if scope in ("vectors", "all"):
        try:
            qdrant = getattr(context, "qdrant_service", None)
            if qdrant is None:
                summary["vectors"] = {
                    "available": False,
                    "error": "qdrant_service not configured",
                }
            else:
                collections = await qdrant.list_collections()
                summary["vectors"] = {
                    "available": True,
                    "collections": collections,
                    "count": len(collections),
                }
        except Exception as exc:
            summary["vectors"] = {"available": False, "error": str(exc)}

    if scope in ("guard", "all"):
        summary["guard"] = {
            "available": False,
            "error": "guard analyzer not implemented (see #502)",
        }

    return summary


# ---------- /decisions ----------------------------------------------------


# ID: 11fbfaf7-63ca-48d7-af3e-a3327139c1f2
def _trace_to_dict(trace: Any) -> dict:
    """Serialise a DecisionTrace ORM row into a JSON-safe dict."""
    return {
        "session_id": getattr(trace, "session_id", None),
        "agent_id": getattr(trace, "agent_id", None),
        "pattern": getattr(trace, "pattern", None),
        "outcome": getattr(trace, "outcome", None),
        "summary": getattr(trace, "summary", None),
        "created_at": (
            trace.created_at.isoformat()
            if getattr(trace, "created_at", None) is not None
            else None
        ),
    }


# ID: 2d0b17eb-1c59-4a9f-afa7-d82ff6c9f037
async def get_decisions(
    *,
    session_id: str | None = None,
    agent: str | None = None,
    pattern: str | None = None,
    limit: int = 50,
    after_cursor: str | None = None,
) -> dict:
    """Return recent decision traces filtered by the supplied criteria.

    Backed by DecisionTraceRepository. When `session_id` is supplied
    only that trace is returned. Otherwise the recent feed is keyset-paged
    by `limit` and `after_cursor`, filtered by `agent` and `pattern`.
    """
    async with DecisionTraceRepository.open() as repo:
        if session_id:
            trace = await repo.get_by_session_id(session_id)
            return {
                "count": 1 if trace else 0,
                "has_more": False,
                "next_cursor": None,
                "traces": [_trace_to_dict(trace)] if trace else [],
            }
        traces, has_more, next_cursor = await repo.get_recent_paginated(
            limit=limit,
            after_cursor=after_cursor,
            agent_name=agent,
        )
        rows = [_trace_to_dict(t) for t in traces]
        if pattern:
            rows = [r for r in rows if r.get("pattern") == pattern]
        return {
            "count": len(rows),
            "has_more": has_more,
            "next_cursor": next_cursor,
            "traces": rows,
        }


# ID: 237e4592-f2d1-4ea5-8fa3-2673ceaa0c58
async def get_decisions_patterns(*, days: int = 7) -> dict:
    """Return per-pattern use/violation stats over the last ``days`` days.

    ``patterns`` maps each pattern (a key of a trace's ``pattern_stats``)
    to ``{count, violations, success_rate, decisions}`` — the shape
    ``core-admin inspect patterns`` renders.
    """
    async with DecisionTraceRepository.open() as repo:
        stats = await repo.get_pattern_summary(days)
    return {"days": days, "patterns": stats}


# ---------- /refusals -----------------------------------------------------


# ID: b23ea4f6-fd42-490f-b496-4bf98809f160
def _refusal_to_dict(record: Any) -> dict:
    """Serialise a RefusalRecord ORM row into a JSON-safe dict."""
    return {
        "id": str(record.id) if getattr(record, "id", None) is not None else None,
        "component_id": getattr(record, "component_id", None),
        "phase": getattr(record, "phase", None),
        "refusal_type": getattr(record, "refusal_type", None),
        "reason": getattr(record, "reason", None),
        "suggested_action": getattr(record, "suggested_action", None),
        "confidence": getattr(record, "confidence", None),
        "session_id": getattr(record, "session_id", None),
        "created_at": (
            record.created_at.isoformat()
            if getattr(record, "created_at", None) is not None
            else None
        ),
    }


# ID: 31058e7f-bd1f-4752-9dbe-cea90c87aecc
async def get_refusals(
    *,
    refusal_type: str | None = None,
    session_id: str | None = None,
    limit: int = 50,
) -> dict:
    """Return recent refusal records filtered by type/session."""
    repo = RefusalRepository()
    if session_id:
        records = await repo.get_by_session(session_id)
    elif refusal_type:
        records = await repo.get_by_type(refusal_type, limit=limit)
    else:
        records = await repo.get_recent(limit=limit, refusal_type=None)
    return {
        "count": len(records),
        "refusals": [_refusal_to_dict(r) for r in records],
    }


# ID: deba1bdb-e16d-4996-8f1d-906c9da0c6ce
async def get_refusals_stats(*, days: int = 7) -> dict:
    """Return refusal statistics by type across the lookback window."""
    repo = RefusalRepository()
    stats = await repo.get_statistics(days=days)
    by_type = await repo.count_by_type(days=days)
    return {"days": days, "stats": stats, "counts_by_type": by_type}


# ---------- /analysis -----------------------------------------------------


# ID: cfbef0bb-2cba-44be-a771-d861b36f9132
async def get_analysis_duplicates(
    context: CoreContext, *, threshold: float = 0.85
) -> dict:
    """Return semantic-code duplication candidates.

    Wraps `body.self_healing.duplicates_service.inspect_duplicates_async`.
    The service prints to console pre-cutover; here we capture the
    underlying finding list when available, otherwise fall back to the
    success/failure shape.
    """
    from body.self_healing.duplicates_service import inspect_duplicates_async

    try:
        await inspect_duplicates_async(context, threshold)
        return {"ok": True, "threshold": threshold, "note": "results emitted to logs"}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


# The raw callable is not JSON; the rest are audit-only walker fields.
_COMMAND_TREE_DROPPED_FIELDS = frozenset(
    {"callback", "file_path", "params_list", "has_callback", "has_explicit_meta"}
)


# ID: 2f3a4b5c-6d7e-4f80-91a2-b3c4d5e6f708
def get_analysis_command_tree() -> dict:
    """Return the introspected CLI command hierarchy.

    Walks the live `core-admin` Typer app with the same walker the
    cli_gate audit and the command DB sync use, and returns one JSON-safe
    row per command (the raw callback and audit-only fields dropped).
    Post-extraction (ADR-050) the endpoint's semantics shift to "API
    endpoint tree"; that re-binding is tracked as a follow-up ADR per
    ADR-057 D3.
    """
    from cli.admin_cli import app as main_app
    from shared.cli.app_introspection import walk_typer_app
    from shared.protocols.typer_protocols import TyperAppLike

    rows = [
        {k: v for k, v in cmd.items() if k not in _COMMAND_TREE_DROPPED_FIELDS}
        for cmd in walk_typer_app(cast(TyperAppLike, main_app))
    ]
    return {
        "available": True,
        "source": "cli",
        "count": len(rows),
        "commands": rows,
    }


# ID: 3a4b5c6d-7e8f-4091-a2b3-c4d5e6f70819
def get_analysis_test_targets(context: CoreContext) -> dict:
    """Return SIMPLE / COMPLEX classification of public functions under src/.

    Classification is TestTargetAnalyzer's heuristic: radon complexity
    above its threshold, a CoreContext/AsyncSession argument, or I/O
    imports in the file make a function COMPLEX; everything else is
    SIMPLE. Each target carries its repo-relative ``file``. CPU-bound
    (seconds on CORE's own tree) — the route runs it off the event loop.
    """
    from dataclasses import asdict
    from pathlib import Path

    from body.self_healing.test_target_analyzer import TestTargetAnalyzer

    try:
        repo_root = Path(context.git_service.repo_path)
        analyzer = TestTargetAnalyzer()
        targets: list[dict[str, Any]] = []
        for path in sorted((repo_root / "src").rglob("*.py")):
            rel = path.relative_to(repo_root).as_posix()
            targets.extend(
                {"file": rel, **asdict(t)} for t in analyzer.analyze_file(path)
            )
        return {"available": True, "count": len(targets), "targets": targets}
    except Exception as exc:
        logger.warning("inspect_runner: test-target classification failed: %s", exc)
        return {
            "available": False,
            "error": "Test-target classification failed — see server logs.",
            "targets": [],
        }


# ID: ed356df8-f508-450a-85bc-cdc8b3bc2af7
def get_analysis_bridges(*, consuming: str | None = None) -> dict:
    """Return declared architecture bridge points from .intent/architecture/bridges/*.yaml.

    When `consuming` is supplied, filters to bridges whose consuming_types
    include that string. Returns all fields so consumers can render the
    full bridge declaration without additional HTTP calls.
    """
    try:
        from shared.infrastructure.intent.architecture_bridges import (
            bridges_consuming,
            load_bridges,
        )

        bridges = bridges_consuming(consuming) if consuming else load_bridges()
    except Exception as exc:
        logger.error("get_analysis_bridges: failed to load bridges: %s", exc)
        return {
            "available": False,
            "error": "Failed to load architecture bridges — see server logs.",
            "bridges": [],
        }

    def _to_dict(b: Any) -> dict:
        return {
            "id": b.id,
            "title": b.title,
            "description": b.description,
            "bridge_class": b.bridge_class,
            "bridge_layer": b.bridge_layer,
            "source_layer": b.source_layer,
            "source_context": b.source_context,
            "consuming_types": b.consuming_types,
            "sink_target": b.sink_target,
            "sink_layer": b.sink_layer,
            "sink_via": b.sink_via,
            "attribution_mechanism": b.attribution_mechanism,
            "attribution_field": b.attribution_field,
            "attribution_note": b.attribution_note,
            "authority_adrs": b.authority_adrs,
        }

    result = sorted(bridges, key=lambda b: b.id)
    return {
        "available": True,
        "count": len(result),
        "consuming": consuming,
        "bridges": [_to_dict(b) for b in result],
    }


# ---------- /components ---------------------------------------------------


# ID: 85883df2-a504-40ba-abbf-9c633c2cbe7c
def get_components_list(*, filter_type: str | None = None) -> dict:
    """Return the registered V2 component inventory.

    Walks the canonical component packages and instantiates each
    discovered class to read its declared phase and description. The
    `filter_type` parameter is a case-insensitive substring match
    against the package label (e.g. "analyzers", "strategists"). Rows
    that fail to instantiate are surfaced with `ok=False` and an error
    description so the route still returns a 200.
    """
    from shared.component_primitive import discover_components

    rows: list[dict[str, Any]] = []
    for label, package in COMPONENT_PACKAGES.items():
        if filter_type and filter_type.lower() not in label.lower():
            continue
        try:
            components = discover_components(package)
        except Exception as exc:
            rows.append(
                {
                    "phase": "ERROR",
                    "type": label,
                    "component_id": package,
                    "description": f"Discovery failed: {type(exc).__name__}: {exc}",
                    "ok": False,
                }
            )
            continue
        for cid, cls in sorted(components.items()):
            try:
                instance = cls()
                rows.append(
                    {
                        "phase": instance.phase.value.upper(),
                        "type": label,
                        "component_id": cid,
                        "description": instance.description,
                        "ok": True,
                    }
                )
            except Exception as exc:
                rows.append(
                    {
                        "phase": "ERROR",
                        "type": label,
                        "component_id": cid,
                        "description": f"Initialization failed: {type(exc).__name__}: {exc}",
                        "ok": False,
                    }
                )
    return {"count": len(rows), "components": rows}


# ---------- /search -------------------------------------------------------


# ID: e882584c-533c-4267-bda0-83c8f1cadede
async def get_search_capabilities(
    context: CoreContext, *, q: str, limit: int = 10
) -> dict:
    """Return semantic capability search hits via the Will cognitive service.

    Delegates to `context.cognitive_service.search_capabilities`. If the
    cognitive service is not attached to the context (e.g. daemon
    started without LLM orchestration), returns `available=False` with
    an empty result list so the route still returns a 200.
    """
    cognitive_service = getattr(context, "cognitive_service", None)
    if cognitive_service is None:
        return {
            "query": q,
            "available": False,
            "error": "cognitive_service not configured",
            "count": 0,
            "results": [],
        }
    try:
        results = await cognitive_service.search_capabilities(q, limit=limit)
    except Exception as exc:
        return {
            "query": q,
            "available": False,
            "error": f"{type(exc).__name__}: {exc}",
            "count": 0,
            "results": [],
        }
    results = list(results or [])
    return {
        "query": q,
        "available": True,
        "count": len(results),
        "results": results,
    }


# ID: 421fdd90-15da-47ac-aeb3-4ed9a4413d78
async def get_search_commands(session: Any, *, q: str, limit: int = 25) -> dict:
    """Fuzzy substring search over the CLI command registry.

    Case-insensitive match against `name`, `summary`, and `help_text`
    columns of `core.cli_commands`. Returns a {query, count, results}
    envelope matching the `/search/capabilities` response shape so
    consumers can render both endpoints uniformly. ADR-057 D5 Phase 3b
    (#363 — hub_search_cmd extraction).
    """
    try:
        result = await session.execute(
            text(
                """
                SELECT name, module, summary, help_text
                FROM core.cli_commands
                WHERE position(lower(:term) IN lower(name)) > 0
                   OR position(lower(:term) IN lower(coalesce(summary, ''))) > 0
                   OR position(lower(:term) IN lower(coalesce(help_text, ''))) > 0
                ORDER BY name
                LIMIT :limit
                """
            ),
            {"term": q, "limit": limit},
        )
        rows = result.all()
    except Exception as exc:
        return {
            "query": q,
            "available": False,
            "error": f"{type(exc).__name__}: {exc}",
            "count": 0,
            "results": [],
        }

    results = [
        {
            "command": row.name,
            "module": row.module or "",
            "description": (row.summary or row.help_text or ""),
        }
        for row in rows
    ]
    return {
        "query": q,
        "available": True,
        "count": len(results),
        "results": results,
    }
