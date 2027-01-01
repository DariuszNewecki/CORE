from __future__ import annotations


# ID: d1b60f08-54cf-4b2f-b925-b35fc58a111a
def test_action_seed_external_run_resources():
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock, patch

    from body.atomic.external_run_seed_actions import (
        ACTION_ID,
        action_seed_external_run_resources,
    )
    from shared.action_types import ActionImpact, ActionResult
    from shared.governance_token import authorize_execution
    from shared.infrastructure.intent.capability_taxonomy import CapabilityTaxonomyError
    from shared.infrastructure.intent.external_run_seed import SeedDocument, SeedError

    module_path = "body.atomic.external_run_seed_actions"

    # ID: e605018a-53a9-49f2-9543-b954bc7882e0
    def make_seed(**overrides):
        data = {
            "resources": (
                {
                    "name": "res_a",
                    "model_digest": "sha256:abc",
                    "env_prefix": "RES_A",
                    "provided_capabilities": ["cap.one"],
                    "is_available": True,
                    "model_name": "m",
                    "api_url": "http://x",
                    "locality": "local",
                    "max_concurrent": 2,
                    "rate_limit_seconds": 1,
                    "retry_attempts": 3,
                    "retry_backoff_seconds": 1,
                    "health_status": "ok",
                },
            ),
            "assignments": (
                {
                    "role": "planner",
                    "resource": "res_a",
                    "priority": 1,
                    "is_active": True,
                },
            ),
            "system_config": {"operating_mode": "local", "llm_enabled": True},
            "source_dir": "/tmp/seed",
            "file_hashes": {},
        }
        data.update(overrides)
        return SeedDocument(**data)

    # ID: ebf09064-6faf-4098-9a3a-668e30a8758b
    def run_coro(coro):
        return asyncio.run(coro)

    # ---------------------------------------------------------------
    # Early refusals that never touch the taxonomy or DB
    # ---------------------------------------------------------------
    with authorize_execution(ACTION_ID):
        res = run_coro(action_seed_external_run_resources(SimpleNamespace(), seed=None))
    assert res.ok is False
    assert res.action_id == ACTION_ID
    assert "seed document is required" in res.data.get("error", "")

    with authorize_execution(ACTION_ID):
        res = run_coro(
            action_seed_external_run_resources(
                SimpleNamespace(), seed=make_seed(), expected_database=None
            )
        )
    assert res.ok is False
    assert "expected_database" in res.data.get("error", "")

    # validate_isolated_database_name raises SeedError -> refusal
    with patch(
        f"{module_path}.validate_isolated_database_name",
        side_effect=SeedError("not an isolated database"),
    ):
        with authorize_execution(ACTION_ID):
            res = run_coro(
                action_seed_external_run_resources(
                    SimpleNamespace(),
                    seed=make_seed(),
                    expected_database="core_unitd_abcdef0123456789",
                )
            )
    assert res.ok is False
    assert "not an isolated database" in res.data.get("error", "")

    # taxonomy unreadable -> refusal
    with (
        patch(f"{module_path}.validate_isolated_database_name", return_value=None),
        patch(
            f"{module_path}.load_capability_taxonomy",
            side_effect=CapabilityTaxonomyError("broken"),
        ),
    ):
        with authorize_execution(ACTION_ID):
            res = run_coro(
                action_seed_external_run_resources(
                    SimpleNamespace(),
                    seed=make_seed(),
                    expected_database="core_unitd_abcdef0123456789",
                )
            )
    assert res.ok is False
    assert "capability taxonomy unreadable" in res.data.get("error", "")

    # unknown fields and validation violations
    bad_seed = make_seed(
        resources=(
            {
                "name": "res_bad",
                "totally_unknown": 1,
            },
        ),
        assignments=(),
    )
    with (
        patch(f"{module_path}.validate_isolated_database_name", return_value=None),
        patch(
            f"{module_path}.load_capability_taxonomy",
            return_value=frozenset({"cap.one"}),
        ),
        patch(
            f"{module_path}.validate_llm_resource_definition",
            return_value=["missing env_prefix"],
        ),
    ):
        with authorize_execution(ACTION_ID):
            res = run_coro(
                action_seed_external_run_resources(
                    SimpleNamespace(),
                    seed=bad_seed,
                    expected_database="core_unitd_abcdef0123456789",
                )
            )
    assert res.ok is False
    assert "llm_resources definitions invalid" in res.data.get("error", "")
    violations = res.data.get("violations")
    assert violations is not None
    assert "res_bad" in violations
    found = violations["res_bad"]
    assert any("missing env_prefix" in f for f in found)
    assert any("unknown fields" in f and "totally_unknown" in f for f in found)

    # ---------------------------------------------------------------
    # DB-connected paths: use a fake async session and a fake context mgr
    # ---------------------------------------------------------------
    # ID: 9f11e90e-afa0-45a6-a672-531533766712
    class FakeResult:
        def __init__(self, scalar=None, rows=None):
            self._scalar = scalar
            self._rows = rows or []

        # ID: 5c0d1c48-8499-415c-8d75-97ef390f2e50
        def scalar_one(self):
            return self._scalar

        # ID: c37c9fa6-56de-4c4c-9a11-67f09c35ac90
        def scalar_one_or_none(self):
            return self._scalar

        # ID: dd54fba6-479e-4b65-afaa-6d55fbdba3ec
        def all(self):
            return self._rows

    # ID: f92bdc68-2867-4e50-a78b-6fc852d81040
    class FakeSession:
        def __init__(self, responder):
            self._responder = responder
            self.added = []
            self.executed = []
            self.flushed = 0
            self.committed = 0

        # ID: 512c6c6c-690b-49a8-8975-3b2818d9316f
        async def execute(self, stmt, params=None):
            sql = str(stmt)
            self.executed.append((sql, params))
            return self._responder(sql, params)

        # ID: c8a8e5b7-62a6-402f-ade5-69dccc41ed7f
        def add(self, obj):
            self.added.append(obj)

        # ID: b71373b0-6ccf-4258-9598-a47a844a4317
        async def flush(self):
            self.flushed += 1

        # ID: f9dfe503-8b9a-4601-8573-a38b7a6456ff
        async def commit(self):
            self.committed += 1

    # ID: 63875690-0689-4a1b-8086-ea3b5fcdf493
    def make_session_cm(session):
        cm = AsyncMock()
        cm.__aenter__ = AsyncMock(return_value=session)
        cm.__aexit__ = AsyncMock(return_value=False)
        return cm

    seed = make_seed()
    db_name = "core_unitd_abcdef0123456789"

    common_patches = [
        patch(f"{module_path}.validate_isolated_database_name", return_value=None),
        patch(
            f"{module_path}.load_capability_taxonomy",
            return_value=frozenset({"cap.one"}),
        ),
        patch(f"{module_path}.validate_llm_resource_definition", return_value=[]),
    ]
    for p in common_patches:
        p.start()

    try:
        # --- wrong connected database -> refusal ---
        # ID: fa3ceaa4-d6fa-48b2-bafa-5c1d1b6657aa
        def resp_wrong_db(sql, params):
            if "current_database" in sql:
                return FakeResult(scalar="other_db")
            raise AssertionError("should stop after isolation check")

        session = FakeSession(resp_wrong_db)
        with patch(f"{module_path}.get_session", return_value=make_session_cm(session)):
            with authorize_execution(ACTION_ID):
                res = run_coro(
                    action_seed_external_run_resources(
                        SimpleNamespace(), seed=seed, expected_database=db_name
                    )
                )
        assert res.ok is False
        assert "other_db" in res.data.get("error", "")
        assert db_name in res.data.get("error", "")

        # --- occupied rows -> refusal with occupied data ---
        # ID: fd4cd687-1c41-4e45-8667-9d45eb41b1ca
        def resp_occupied(sql, params):
            if "current_database" in sql:
                return FakeResult(scalar=db_name)
            if "llm_resources" in sql:
                return FakeResult(scalar=3)
            if "role_resource_assignments" in sql:
                return FakeResult(scalar=0)
            raise AssertionError(f"unexpected sql: {sql}")

        session = FakeSession(resp_occupied)
        with patch(f"{module_path}.get_session", return_value=make_session_cm(session)):
            with authorize_execution(ACTION_ID):
                res = run_coro(
                    action_seed_external_run_resources(
                        SimpleNamespace(), seed=seed, expected_database=db_name
                    )
                )
        assert res.ok is False
        assert "already carries seedable rows" in res.data.get("error", "")
        assert res.data.get("occupied") == {"llm_resources": 3}

        # --- no system_config row -> refusal ---
        # ID: 4fff1710-f18f-4bb7-a865-65b9e994f1af
        def resp_no_config(sql, params):
            if "current_database" in sql:
                return FakeResult(scalar=db_name)
            if "llm_resources" in sql:
                return FakeResult(scalar=0)
            if "role_resource_assignments" in sql:
                return FakeResult(scalar=0)
            if "system_config" in sql:
                return FakeResult(scalar=None)
            raise AssertionError(f"unexpected sql: {sql}")

        session = FakeSession(resp_no_config)
        with patch(f"{module_path}.get_session", return_value=make_session_cm(session)):
            with authorize_execution(ACTION_ID):
                res = run_coro(
                    action_seed_external_run_resources(
                        SimpleNamespace(), seed=seed, expected_database=db_name
                    )
                )
        assert res.ok is False
        assert "core.system_config has no row" in res.data.get("error", "")

        # --- missing roles -> refusal ---
        # ID: ae259d48-03d2-4589-a5c3-fdfca524f764
        def resp_missing_roles(sql, params):
            if "current_database" in sql:
                return FakeResult(scalar=db_name)
            if "llm_resources" in sql:
                return FakeResult(scalar=0)
            if "role_resource_assignments" in sql:
                return FakeResult(scalar=0)
            if "system_config" in sql:
                return FakeResult(scalar=MagicMock())
            if "cognitive_roles" in sql:
                return FakeResult(rows=[("other_role",)])
            raise AssertionError(f"unexpected sql: {sql}")

        session = FakeSession(resp_missing_roles)
        with patch(f"{module_path}.get_session", return_value=make_session_cm(session)):
            with authorize_execution(ACTION_ID):
                res = run_coro(
                    action_seed_external_run_resources(
                        SimpleNamespace(), seed=seed, expected_database=db_name
                    )
                )
        assert res.ok is False
        assert "roles not present in the isolated database" in res.data.get("error", "")
        assert "planner" in res.data.get("error", "")

        # --- dry-run succeeds, plan data, no writes ---
        # ID: 7bda97e2-2026-4839-a369-e3d310e3d2c8
        def resp_ok(sql, params):
            if "current_database" in sql:
                return FakeResult(scalar=db_name)
            if "llm_resources" in sql:
                return FakeResult(scalar=0)
            if "role_resource_assignments" in sql:
                return FakeResult(scalar=0)
            if "system_config" in sql:
                return FakeResult(scalar=MagicMock())
            if "cognitive_roles" in sql:
                return FakeResult(rows=[("planner",)])
            raise AssertionError(f"unexpected sql: {sql}")

        session = FakeSession(resp_ok)
        with patch(f"{module_path}.get_session", return_value=make_session_cm(session)):
            with authorize_execution(ACTION_ID):
                res = run_coro(
                    action_seed_external_run_resources(
                        SimpleNamespace(),
                        write=False,
                        seed=seed,
                        expected_database=db_name,
                    )
                )
        assert isinstance(res, ActionResult)
        assert res.ok is True
        assert res.action_id == ACTION_ID
        assert res.impact == ActionImpact.WRITE_DATA
        assert res.data["database"] == db_name
        assert res.data["llm_resources"] == ["res_a"]
        assert res.data["assignments"] == ["planner->res_a@1"]
        assert res.data["dry_run"] is True
        assert res.data["system_config"] == {
            "operating_mode": "local",
            "llm_enabled": True,
        }
        assert session.added == []
        assert session.committed == 0

        # --- write=True applies changes and commits ---
        session = FakeSession(resp_ok)
        with patch(f"{module_path}.get_session", return_value=make_session_cm(session)):
            with authorize_execution(ACTION_ID):
                res = run_coro(
                    action_seed_external_run_resources(
                        SimpleNamespace(),
                        write=True,
                        seed=seed,
                        expected_database=db_name,
                    )
                )
        assert res.ok is True
        assert res.data["dry_run"] is False
        assert res.impact == ActionImpact.WRITE_DATA
        assert session.committed == 1
        assert session.flushed >= 2
        assert len(session.added) == 2
        added_types = [type(o).__name__ for o in session.added]
        assert "LlmResource" in added_types
        assert "RoleResourceAssignment" in added_types

        # --- exception inside DB block -> rolled-back failure result ---
        # ID: e6c6dd83-3c05-4871-a521-d1c915fe0219
        def resp_boom(sql, params):
            raise RuntimeError("boom")

        session = FakeSession(resp_boom)
        with patch(f"{module_path}.get_session", return_value=make_session_cm(session)):
            with authorize_execution(ACTION_ID):
                res = run_coro(
                    action_seed_external_run_resources(
                        SimpleNamespace(), seed=seed, expected_database=db_name
                    )
                )
        assert res.ok is False
        assert res.action_id == ACTION_ID
        assert res.data["error"] == "boom"
        assert res.data["error_type"] == "RuntimeError"
        assert session.committed == 0
    finally:
        for p in common_patches:
            p.stop()
