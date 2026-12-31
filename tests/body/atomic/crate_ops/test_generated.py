from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch


# ID: e4c8015d-0eae-4bf7-965e-f857343252db
def test_action_create_crate():
    from body.atomic.crate_ops import action_create_crate
    from shared.action_types import ActionResult
    from shared.governance_token import authorize_execution

    core_context = MagicMock()
    payload_files = {"README.md": "hello"}
    expected = ActionResult(
        action_id="crate.create",
        ok=True,
        data={"crate": "ok"},
        duration_sec=0.1,
    )

    service_instance = MagicMock()
    service_instance.create_intent_crate = AsyncMock(return_value=expected)

    with patch(
        "body.services.crate_creation_service.CrateCreationService",
        return_value=service_instance,
    ) as service_cls:
        with authorize_execution("crate.create"):
            result = (
                __import__("asyncio")
                .get_event_loop()
                .run_until_complete(
                    action_create_crate("Build a crate", payload_files, core_context)
                )
            )

        service_cls.assert_called_once_with(core_context)
        service_instance.create_intent_crate.assert_awaited_once_with(
            intent="Build a crate", payload_files=payload_files
        )
        assert result is expected
        assert result.ok is True

    # Failure case: service raises -> ActionResult with ok=False and error data
    failing_service = MagicMock()
    failing_service.create_intent_crate = AsyncMock(side_effect=RuntimeError("boom"))

    with patch(
        "body.services.crate_creation_service.CrateCreationService",
        return_value=failing_service,
    ):
        with authorize_execution("crate.create"):
            failure = (
                __import__("asyncio")
                .get_event_loop()
                .run_until_complete(
                    action_create_crate("Build a crate", payload_files, core_context)
                )
            )

        assert isinstance(failure, ActionResult)
        assert failure.action_id == "crate.create"
        assert failure.ok is False
        assert failure.data == {"error": "boom"}
        assert failure.duration_sec >= 0

    # Failure case: constructing the service raises -> caught too
    with patch(
        "body.services.crate_creation_service.CrateCreationService",
        side_effect=ValueError("init failed"),
    ):
        with authorize_execution("crate.create"):
            init_failure = (
                __import__("asyncio")
                .get_event_loop()
                .run_until_complete(
                    action_create_crate("Build a crate", payload_files, core_context)
                )
            )

        assert init_failure.action_id == "crate.create"
        assert init_failure.ok is False
        assert init_failure.data == {"error": "init failed"}
