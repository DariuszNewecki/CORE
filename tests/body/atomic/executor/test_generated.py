from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from body.atomic.executor import ActionExecutor
from shared.action_types import ActionResult


def _mk_definition(
    action_id="a.test", executor=None, impact_level="safe", artifact_type=()
):
    async def _default_exec(**kwargs):
        return ActionResult(action_id=action_id, ok=True, data={"done": True})

    return SimpleNamespace(
        action_id=action_id,
        description="test",
        category=SimpleNamespace(value="cat"),
        policies=[],
        executor=executor or _default_exec,
        impact_level=impact_level,
        artifact_type=artifact_type,
        requires_db=False,
        requires_vectors=False,
        remediates=[],
        runs_candidate_code=False,
    )


# ID: cd5a6fed-920d-4162-a328-0d12ea07422e
def test_ActionExecutor():
    # ---------- 1. Constructor ----------
    core_context = MagicMock(name="core_context")
    core_context.db_available = True
    core_context.qdrant_service = MagicMock()

    registry = MagicMock(name="registry")
    registry.get.return_value = None
    registry.list_all.return_value = []
    registry.get_by_category.return_value = []

    sandbox = MagicMock(name="sandbox")
    sandbox.build_execution_context.return_value = (core_context, None)

    with (
        patch("body.atomic.executor.action_registry", registry),
        patch("body.atomic.executor.SandboxLifecycle", return_value=sandbox),
        patch("body.atomic.executor.load_action_risk_raw", return_value={"a.test": {}}),
    ):
        executor = ActionExecutor(core_context)

    assert executor.core_context is core_context
    assert executor.registry is registry
    assert executor._sandbox is sandbox
    registry.apply_risk_config.assert_called_once_with({"a.test": {}})

    # Helper to build an executor without re-running the patched constructor.
    def _fresh():
        return executor

    recorder = AsyncMock(name="recorder")
    recorder.record = AsyncMock(return_value=None)

    audit_patch = patch(
        "body.atomic.executor.ActionAuditRecorder", return_value=recorder
    )

    intent_repo = MagicMock(name="intent_repo")
    intent_repo.list_policies.return_value = []
    intent_repo.list_artifact_types.return_value = []

    containment_patch = patch(
        "body.atomic.executor._check_physical_containment", return_value=None
    )
    validate_patch = patch(
        "body.atomic.executor._validate_action_result", side_effect=lambda a, r: r
    )

    # ID: 15d812d3-b2bc-42cb-8231-ca0031f74c05
    async def run_all():
        # ---------- 2. Action not found ----------
        executor.registry.get.return_value = None
        with (
            audit_patch,
            containment_patch,
            validate_patch,
            patch(
                "body.atomic.executor.get_intent_repository", return_value=intent_repo
            ),
            patch("body.atomic.executor.current_approval_authority", return_value=None),
        ):
            res = await executor.execute("missing.action")
        assert res.ok is False
        assert "not found" in res.data["error"].lower()
        assert res.action_id == "missing.action"

        # ---------- 3. Unregistered artifact_type refused ----------
        defn = _mk_definition(artifact_type=("at.not_registered",))
        executor.registry.get.return_value = defn
        intent_repo.list_artifact_types.return_value = []
        with (
            audit_patch,
            containment_patch,
            validate_patch,
            patch(
                "body.atomic.executor.get_intent_repository", return_value=intent_repo
            ),
            patch("body.atomic.executor.current_approval_authority", return_value=None),
        ):
            res = await executor.execute(defn.action_id)
        assert res.ok is False
        assert res.data["unregistered_artifact_types"] == ["at.not_registered"]

        # ---------- 4. Policy validation failure ----------
        defn = _mk_definition(action_id="a.policy", artifact_type=())
        defn.policies = ["rules/x/1"]
        intent_repo.list_policies.return_value = []  # missing
        executor.registry.get.return_value = defn
        with (
            audit_patch,
            containment_patch,
            validate_patch,
            patch(
                "shared.infrastructure.intent.intent_repository.get_intent_repository",
                return_value=intent_repo,
            ),
            patch(
                "body.atomic.executor.get_intent_repository", return_value=intent_repo
            ),
            patch("body.atomic.executor.current_approval_authority", return_value=None),
        ):
            res = await executor.execute(defn.action_id)
        assert res.ok is False
        assert res.data["error"] == "Policy validation failed"
        assert "rules/x/1" in res.data["details"]["missing"]

        # ---------- 5. Authorization failure (dangerous write, no governor) ----------
        defn = _mk_definition(
            action_id="a.danger", impact_level="dangerous", artifact_type=()
        )
        intent_repo.list_policies.return_value = []
        executor.registry.get.return_value = defn
        with (
            audit_patch,
            containment_patch,
            validate_patch,
            patch(
                "shared.infrastructure.intent.intent_repository.get_intent_repository",
                return_value=intent_repo,
            ),
            patch(
                "body.atomic.executor.get_intent_repository", return_value=intent_repo
            ),
            patch("body.atomic.executor.current_approval_authority", return_value=None),
            patch("body.atomic.executor.authorize_execution", MagicMock()),
            patch("body.atomic.executor._metadata_scope", MagicMock()),
        ):
            res = await executor.execute(defn.action_id, write=True)
        assert res.ok is False
        assert res.data["error"] == "Authorization failed"

        # ---------- 6. Physical containment violation ----------
        defn = _mk_definition(action_id="a.contain", artifact_type=())
        executor.registry.get.return_value = defn
        with (
            patch(
                "body.atomic.executor._check_physical_containment",
                return_value="escape",
            ),
            patch(
                "body.atomic.executor.get_intent_repository", return_value=intent_repo
            ),
            patch("body.atomic.executor.current_approval_authority", return_value=None),
            audit_patch,
            validate_patch,
        ):
            res = await executor.execute(defn.action_id)
        assert res.ok is False
        assert res.data["error"] == "Physical containment violation"
        assert res.data["details"] == "escape"

        # ---------- 7. Normal success path ----------
        defn = _mk_definition(action_id="a.ok", artifact_type=())
        executor.registry.get.return_value = defn
        recorder.record.return_value = None
        with (
            patch(
                "body.atomic.executor._check_physical_containment", return_value=None
            ),
            patch(
                "body.atomic.executor.get_intent_repository", return_value=intent_repo
            ),
            patch("body.atomic.executor.current_approval_authority", return_value=None),
            patch("body.atomic.executor.authorize_execution", MagicMock()),
            patch("body.atomic.executor._metadata_scope", MagicMock()),
            audit_patch,
            validate_patch,
        ):
            res = await executor.execute(defn.action_id)
        assert res.ok is True
        assert res.data == {"done": True}

        # ---------- 8. Execution exception caught ----------
        # ID: d8fab6f4-caad-49b9-9b03-734241265fe7
        async def boom(**kwargs):
            raise ValueError("kaboom")

        defn = _mk_definition(action_id="a.boom", executor=boom, artifact_type=())
        executor.registry.get.return_value = defn
        recorder.record.return_value = None
        with (
            patch(
                "body.atomic.executor._check_physical_containment", return_value=None
            ),
            patch(
                "body.atomic.executor.get_intent_repository", return_value=intent_repo
            ),
            patch("body.atomic.executor.current_approval_authority", return_value=None),
            patch("body.atomic.executor.authorize_execution", MagicMock()),
            patch("body.atomic.executor._metadata_scope", MagicMock()),
            audit_patch,
            validate_patch,
        ):
            res = await executor.execute(defn.action_id)
        assert res.ok is False
        assert res.data["error"] == "kaboom"
        assert res.data["error_type"] == "ValueError"

        # ---------- 9. Audit gap downgrades success to failure ----------
        defn = _mk_definition(action_id="a.audit", artifact_type=())
        executor.registry.get.return_value = defn
        recorder.record.return_value = "db down"
        with (
            patch(
                "body.atomic.executor._check_physical_containment", return_value=None
            ),
            patch(
                "body.atomic.executor.get_intent_repository", return_value=intent_repo
            ),
            patch("body.atomic.executor.current_approval_authority", return_value=None),
            patch("body.atomic.executor.authorize_execution", MagicMock()),
            patch("body.atomic.executor._metadata_scope", MagicMock()),
            audit_patch,
            validate_patch,
        ):
            res = await executor.execute(defn.action_id)
        assert res.ok is False
        assert res.data["error"] == "db down"
        assert res.data["error_type"] == "AuditRecordLost"
        assert res.data["action_ok"] is True

    asyncio.run(run_all())
