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


from shared.governance_token import authorize_execution


# ID: 77b0d72a-079c-46c5-8ec8-15e1ec335099
def test_ActionExecutor_execute():
    # Build a real ActionExecutor without invoking the heavy __init__ side effects
    executor = ActionExecutor.__new__(ActionExecutor)
    executor.core_context = MagicMock()

    # ---------------- Failure 1: action not found ----------------
    registry = MagicMock()
    registry.get.return_value = None
    registry.list_all.return_value = []
    executor.registry = registry

    with authorize_execution("action.execute"):
        res = asyncio.run(executor.execute("action.execute"))

    assert res.ok is False
    assert "Action not found" in res.data["error"]

    # ---------------- Failure 2: unregistered artifact_type ----------------
    defined_definition = SimpleNamespace(
        action_id="test.action",
        category=SimpleNamespace(value="read"),
        impact_level="read",
        artifact_type=("weird.artifact",),
        executor=AsyncMock(return_value={"x": 1}),
    )
    registry.get.return_value = defined_definition
    registry.list_all.return_value = [defined_definition]

    intent_repo = MagicMock()
    intent_repo.list_artifact_types.return_value = []
    with patch(
        "body.atomic.executor.get_intent_repository",
        return_value=intent_repo,
    ):
        with authorize_execution("test.action"):
            res = asyncio.run(executor.execute("test.action"))
    assert res.ok is False
    assert "unregistered artifact_type" in res.data["error"]

    # Definition without artifact_type bypasses the F-43 registry-coupling check
    clean_definition = SimpleNamespace(
        action_id="test.action",
        category=SimpleNamespace(value="read"),
        impact_level="read",
        artifact_type=(),
        executor=AsyncMock(return_value={"x": 1}),
    )
    registry.get.return_value = clean_definition
    registry.list_all.return_value = [clean_definition]

    # Set up the rest of the executor collaborators
    executor._validate_policies = AsyncMock(
        return_value={"ok": False, "reason": "nope"}
    )
    executor._check_authorization = MagicMock(return_value={"authorized": True})
    executor._pre_execute_hooks = AsyncMock()
    executor._post_execute_hooks = AsyncMock()
    executor._prepare_params = MagicMock(return_value={})
    executor._sandbox = MagicMock()
    executor._sandbox.build_execution_context.return_value = (MagicMock(), None)

    # ---------------- Failure 3: policy validation failure ----------------
    with patch(
        "body.atomic.executor._check_physical_containment",
        return_value=None,
    ):
        with patch("body.atomic.executor.ActionAuditRecorder") as MockAudit:
            MockAudit.return_value.record = AsyncMock(return_value=None)
            with authorize_execution("test.action"):
                res = asyncio.run(executor.execute("test.action"))
    assert res.ok is False
    assert "Policy validation failed" in res.data["error"]

    # ---------------- Failure 4: authorization failed ----------------
    executor._validate_policies = AsyncMock(return_value={"ok": True})
    executor._check_authorization = MagicMock(return_value={"authorized": False})
    with patch(
        "body.atomic.executor._check_physical_containment",
        return_value=None,
    ):
        with patch("body.atomic.executor.ActionAuditRecorder") as MockAudit:
            MockAudit.return_value.record = AsyncMock(return_value=None)
            with authorize_execution("test.action"):
                res = asyncio.run(executor.execute("test.action"))
    assert res.ok is False
    assert "Authorization failed" in res.data["error"]

    # ---------------- Failure 5: physical containment violation ----------------
    executor._check_authorization = MagicMock(return_value={"authorized": True})
    with patch(
        "body.atomic.executor._check_physical_containment",
        return_value="escape detected",
    ):
        with patch("body.atomic.executor.ActionAuditRecorder") as MockAudit:
            MockAudit.return_value.record = AsyncMock(return_value=None)
            with authorize_execution("test.action"):
                res = asyncio.run(executor.execute("test.action"))
    assert res.ok is False
    assert res.data["error"] == "Physical containment violation"

    # ---------------- Failure 6: exception raised by the action ----------------
    failing_definition = SimpleNamespace(
        action_id="test.action",
        category=SimpleNamespace(value="read"),
        impact_level="read",
        artifact_type=(),
        executor=AsyncMock(side_effect=RuntimeError("boom")),
    )
    registry.get.return_value = failing_definition
    registry.list_all.return_value = [failing_definition]
    with patch(
        "body.atomic.executor._check_physical_containment",
        return_value=None,
    ):
        with patch("body.atomic.executor.ActionAuditRecorder") as MockAudit:
            MockAudit.return_value.record = AsyncMock(return_value=None)
            with authorize_execution("test.action"):
                res = asyncio.run(executor.execute("test.action"))
    assert res.ok is False
    assert res.data["error"] == "boom"
    assert res.data["error_type"] == "RuntimeError"

    # ---------------- Failure 7: audit record lost ----------------
    ok_definition = SimpleNamespace(
        action_id="test.action",
        category=SimpleNamespace(value="read"),
        impact_level="read",
        artifact_type=(),
        executor=AsyncMock(return_value={"x": 1}),
    )
    registry.get.return_value = ok_definition
    registry.list_all.return_value = [ok_definition]
    with patch(
        "body.atomic.executor._check_physical_containment",
        return_value=None,
    ):
        with patch(
            "body.atomic.executor._validate_action_result",
            side_effect=lambda aid, rr: ActionResult(
                action_id=aid,
                ok=True,
                data=rr if isinstance(rr, dict) else {"value": rr},
                duration_sec=0.01,
            ),
        ):
            with patch("body.atomic.executor.ActionAuditRecorder") as MockAudit:
                MockAudit.return_value.record = AsyncMock(
                    return_value="audit write failed"
                )
                with authorize_execution("test.action"):
                    res = asyncio.run(executor.execute("test.action"))
    assert res.ok is False
    assert res.data["error"] == "audit write failed"
    assert res.data["error_type"] == "AuditRecordLost"
    assert res.data["action_ok"] is True
    assert res.data["x"] == 1

    # ---------------- Normal execution path ----------------
    with patch(
        "body.atomic.executor._check_physical_containment",
        return_value=None,
    ):
        with patch(
            "body.atomic.executor._validate_action_result",
            side_effect=lambda aid, rr: ActionResult(
                action_id=aid,
                ok=True,
                data=rr if isinstance(rr, dict) else {"value": rr},
                duration_sec=0.01,
            ),
        ):
            with patch("body.atomic.executor.ActionAuditRecorder") as MockAudit:
                MockAudit.return_value.record = AsyncMock(return_value=None)
                with authorize_execution("test.action"):
                    res = asyncio.run(executor.execute("test.action", write=True))
    assert res.ok is True
    assert res.data == {"x": 1}


# ID: 1f03f233-5b56-4179-8ba1-70c54c8c5ee6
def test_ActionExecutor_list_actions():
    core_context = MagicMock()
    category = MagicMock(name="sentinel_category")

    with (
        patch(
            "body.atomic.executor.load_action_risk_raw", return_value={}
        ) as mock_load_risk,
        patch("body.atomic.executor.SandboxLifecycle", return_value=MagicMock()),
        patch("body.atomic.executor.action_registry") as mock_registry,
    ):
        executor = ActionExecutor(core_context)

        mock_registry.apply_risk_config.assert_called_once_with({})
        mock_load_risk.assert_called_once_with()
        assert executor.core_context is core_context
        assert executor.registry is mock_registry

        # Normal case: filtered by category
        mock_registry.get_by_category.return_value = ["action_a"]
        assert executor.list_actions(category) == ["action_a"]
        mock_registry.get_by_category.assert_called_once_with(category)
        mock_registry.list_all.assert_not_called()

        # Normal case: no category -> list_all
        mock_registry.list_all.return_value = ["action_a", "action_b"]
        assert executor.list_actions() == ["action_a", "action_b"]
        mock_registry.list_all.assert_called_once_with()

        # Category passed as None explicitly -> list_all
        mock_registry.list_all.reset_mock()
        assert executor.list_actions(None) == ["action_a", "action_b"]
        mock_registry.list_all.assert_called_once_with()

        # Failure: underlying registry error propagates from get_by_category
        mock_registry.get_by_category.side_effect = RuntimeError("registry boom")
        try:
            executor.list_actions(category)
            raise AssertionError("expected RuntimeError from registry.get_by_category")
        except RuntimeError as exc:
            assert str(exc) == "registry boom"

        # Failure: underlying registry error propagates from list_all
        mock_registry.list_all.side_effect = RuntimeError("list_all boom")
        try:
            executor.list_actions()
            raise AssertionError("expected RuntimeError from registry.list_all")
        except RuntimeError as exc:
            assert str(exc) == "list_all boom"
