from __future__ import annotations

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

from body.atomic.action_audit import ActionAuditRecorder


# ID: d09a6d1f-cb5f-455a-a2fa-1ab02580cd96
def test_ActionAuditRecorder():
    from body.atomic.registry import ActionDefinition
    from shared.action_types import ActionResult

    # ------------------------------------------------------------------
    # Helper builders
    # ------------------------------------------------------------------
    def _make_context(session_factory, session_id="ctx-session-123"):
        registry = MagicMock()
        registry.session = session_factory
        ctx = MagicMock()
        ctx.registry = registry
        ctx.session_id = session_id
        return ctx

    def _make_definition(action_id="act.write.thing", impact_level="high"):
        return ActionDefinition(
            action_id=action_id,
            description="desc",
            category="write",
            policies=[],
            executor=AsyncMock(),
            impact_level=impact_level,
            artifact_type=(),
            requires_db=True,
            requires_vectors=False,
            remediates=[],
            runs_candidate_code=False,
        )

    def _make_result(ok=True, data=None, duration_sec=0.25):
        return ActionResult(
            action_id="act.write.thing",
            ok=ok,
            data=data if data is not None else {"path": "/tmp/x.py"},
            duration_sec=duration_sec,
        )

    # ------------------------------------------------------------------
    # 1) Normal case: INSERT succeeds on first attempt -> returns None
    # ------------------------------------------------------------------
    executed = []

    class _GoodSession:
        def __init__(self):
            self._begin = MagicMock()
            self._begin.__aenter__ = AsyncMock(return_value=None)
            self._begin.__aexit__ = AsyncMock(return_value=False)
            self.execute = AsyncMock(
                side_effect=lambda stmt, params: executed.append((str(stmt), params))
            )

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        # ID: 383d56a2-2f4e-4952-b947-bbef9d426a3a
        def begin(self):
            return self._begin

    # ID: 079f294c-4fc2-4b39-a5e1-79bb33af1f43
    def good_session_factory():
        return _GoodSession()

    ctx = _make_context(good_session_factory)
    recorder = ActionAuditRecorder(ctx)
    definition = _make_definition()
    result = _make_result(ok=True, data={"path": "/tmp/a.py"}, duration_sec=0.5)

    # ID: bd01b2e9-69de-4199-b0f4-442287000743
    async def run_success():
        return await recorder.record(definition, result, write=True)

    out = asyncio.run(run_success())
    assert out is None, "successful insert must return None"
    assert len(executed) == 1
    params = executed[0][1]
    assert params["atype"] == "act.write.thing"
    assert params["ok"] is True
    assert params["path"] == "/tmp/a.py"
    assert params["err"] is None
    assert params["agent"] == "ActionExecutor"
    assert params["dur"] == 500
    meta = json.loads(params["meta"])
    assert meta["write_mode"] is True
    assert meta["impact"] == "high"
    assert meta["session_id"] == "ctx-session-123"

    # ------------------------------------------------------------------
    # 2) Failure fallback: session_id from context var when ctx has none;
    #    error field populated when ok is False
    # ------------------------------------------------------------------
    executed.clear()

    ctx_no_sid = _make_context(good_session_factory, session_id=None)
    # ctx.session_id = None forces fallback to _current_run_id
    ctx_no_sid.session_id = None
    recorder2 = ActionAuditRecorder(ctx_no_sid)
    result_fail = _make_result(
        ok=False, data={"file_path": "/tmp/b.py", "error": "boom"}
    )

    # ID: ba5aabf8-1a51-4479-8be9-51e22305445c
    async def run_fallback_sid():
        return await recorder2.record(definition, result_fail, write=False)

    with patch("body.atomic.action_audit._current_run_id") as mock_ctxvar:
        mock_ctxvar.get = MagicMock(return_value="ctxvar-session-999")
        out2 = asyncio.run(run_fallback_sid())

    assert out2 is None
    assert len(executed) == 1
    params2 = executed[0][1]
    assert params2["ok"] is False
    assert params2["path"] == "/tmp/b.py"  # file_path fallback
    assert params2["err"] == "boom"
    meta2 = json.loads(params2["meta"])
    assert meta2["session_id"] == "ctxvar-session-999"
    assert meta2["write_mode"] is False
    mock_ctxvar.get.assert_called_once_with(None)

    # ------------------------------------------------------------------
    # 3) All attempts fail for a WRITE action -> AUDIT_GAP string returned
    #    and backoff sleeps happen between attempts (2 sleeps for 3 attempts)
    # ------------------------------------------------------------------
    class _BadSession:
        def __init__(self):
            self._begin = MagicMock()
            self._begin.__aenter__ = AsyncMock(return_value=None)
            self._begin.__aexit__ = AsyncMock(return_value=False)
            self.execute = AsyncMock(side_effect=RuntimeError("db down"))

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        # ID: b17140ee-2e51-4e5e-8122-7055a88b1f38
        def begin(self):
            return self._begin

    sleep_calls = []
    real_sleep = asyncio.sleep

    # ID: 3610089d-8cb1-4cf5-babe-32f5f5ea0bf9
    async def fake_sleep(delay, *args, **kwargs):
        sleep_calls.append(delay)
        return await real_sleep(0)

    ctx_bad = _make_context(lambda: _BadSession())
    recorder3 = ActionAuditRecorder(ctx_bad)

    # ID: 90b815fa-18a3-480e-84b0-197372897321
    async def run_write_fail():
        return await recorder3.record(definition, result, write=True)

    with patch("body.atomic.action_audit.asyncio.sleep", side_effect=fake_sleep):
        out3 = asyncio.run(run_write_fail())

    assert isinstance(out3, str), "write action failure must return AUDIT_GAP message"
    assert out3.startswith("AUDIT_GAP:")
    assert "act.write.thing" in out3
    assert "3 attempts" in out3
    assert "db down" in out3
    # 3 attempts -> 2 sleeps with exponential backoff 0.1 then 0.2
    assert len(sleep_calls) == 2
    assert abs(sleep_calls[0] - 0.1) < 1e-9
    assert abs(sleep_calls[1] - 0.2) < 1e-9

    # ------------------------------------------------------------------
    # 4) All attempts fail for a READ action -> returns None (best-effort)
    # ------------------------------------------------------------------
    sleep_calls.clear()
    recorder4 = ActionAuditRecorder(_make_context(lambda: _BadSession()))

    # ID: 6fa367ce-142e-480c-81db-aa1f9111daa7
    async def run_read_fail():
        return await recorder4.record(definition, result, write=False)

    with patch("body.atomic.action_audit.asyncio.sleep", side_effect=fake_sleep):
        out4 = asyncio.run(run_read_fail())

    assert out4 is None, "read action audit failure must remain best-effort (None)"
    assert len(sleep_calls) == 2

    # ------------------------------------------------------------------
    # 5) Recovery after failures: first attempts fail, later attempt succeeds
    # ------------------------------------------------------------------
    call_counter = {"n": 0}

    class _FlakySession:
        def __init__(self):
            self._begin = MagicMock()
            self._begin.__aenter__ = AsyncMock(return_value=None)
            self._begin.__aexit__ = AsyncMock(return_value=False)
            self.execute = AsyncMock(side_effect=self._exec)

        def _exec(self, stmt, params):
            call_counter["n"] += 1
            if call_counter["n"] < 3:
                raise RuntimeError(f"flaky failure #{call_counter['n']}")
            return None

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        # ID: 0bc6c430-3202-43f3-aff2-23f55b58d023
        def begin(self):
            return self._begin

    sleep_calls.clear()
    recorder5 = ActionAuditRecorder(_make_context(lambda: _FlakySession()))

    # ID: 887c2ab2-7f41-4c4a-94c5-7c7330ed1c67
    async def run_flaky():
        return await recorder5.record(definition, result, write=True)

    with patch("body.atomic.action_audit.asyncio.sleep", side_effect=fake_sleep):
        out5 = asyncio.run(run_flaky())

    assert out5 is None, "recovery on a later attempt must return None"
    assert call_counter["n"] == 3
    assert len(sleep_calls) == 2


from types import SimpleNamespace


# ID: 7ff28cf6-4220-44cb-b06e-8336e36e575e
def test_ActionAuditRecorder_record():
    # ID: 45d62eee-e9df-44ee-abeb-9b6bbf2ac931
    async def run():
        definition = SimpleNamespace(action_id="file.write", impact_level="high")
        ok_result = SimpleNamespace(
            ok=True,
            data={"path": "/tmp/x.py"},
            duration_sec=1.5,
        )

        core_context = SimpleNamespace(
            session_id="sess-123",
            registry=SimpleNamespace(session=MagicMock()),
        )
        recorder = ActionAuditRecorder(core_context)
        recorder._AUDIT_MAX_ATTEMPTS = 2
        recorder._AUDIT_BACKOFF_BASE_SEC = 0.01

        # --- Normal case: first attempt persists successfully ---
        session = AsyncMock()
        session.begin = MagicMock()
        begin_ctx = AsyncMock()
        begin_ctx.__aenter__ = AsyncMock(return_value=None)
        begin_ctx.__aexit__ = AsyncMock(return_value=False)
        session.begin.return_value = begin_ctx
        session.execute = AsyncMock()

        sess_ctx = AsyncMock()
        sess_ctx.__aenter__ = AsyncMock(return_value=session)
        sess_ctx.__aexit__ = AsyncMock(return_value=False)
        core_context.registry.session.return_value = sess_ctx

        with patch(
            "body.atomic.action_audit.asyncio.sleep", new=AsyncMock()
        ) as mock_sleep:
            res = await ActionAuditRecorder.record(
                recorder, definition, ok_result, True
            )
            assert res is None
            assert session.execute.await_count == 1
            assert mock_sleep.await_count == 0

            params = session.execute.await_args.args[1]
            assert params["atype"] == "file.write"
            assert params["ok"] is True
            assert params["path"] == "/tmp/x.py"
            assert params["err"] is None
            assert params["agent"] == "ActionExecutor"
            assert params["dur"] == 1500
            meta = json.loads(params["meta"])
            assert meta["write_mode"] is True
            assert meta["impact"] == "high"
            assert meta["session_id"] == "sess-123"

        # --- Failure case, write action: all attempts fail -> returns AUDIT_GAP ---
        session.execute = AsyncMock(side_effect=RuntimeError("db down"))
        with patch(
            "body.atomic.action_audit.asyncio.sleep", new=AsyncMock()
        ) as mock_sleep:
            res = await ActionAuditRecorder.record(
                recorder, definition, ok_result, True
            )
            assert res is not None
            assert res.startswith("AUDIT_GAP: write action file.write")
            assert "2 attempts" in res
            assert "db down" in res
            assert session.execute.await_count == 2
            assert mock_sleep.await_count == 1

        # --- Failure case, read action: all attempts fail -> returns None ---
        session.execute = AsyncMock(side_effect=RuntimeError("db down"))
        with patch(
            "body.atomic.action_audit.asyncio.sleep", new=AsyncMock()
        ) as mock_sleep:
            res = await ActionAuditRecorder.record(
                recorder, definition, ok_result, False
            )
            assert res is None
            assert session.execute.await_count == 2
            assert mock_sleep.await_count == 1

        # --- ok=False result: error extracted, file_path fallback, no session_id fallback ---
        no_sid_context = SimpleNamespace(
            registry=SimpleNamespace(session=MagicMock()),
        )
        recorder_no_sid = ActionAuditRecorder(no_sid_context)
        recorder_no_sid._AUDIT_MAX_ATTEMPTS = 2
        recorder_no_sid._AUDIT_BACKOFF_BASE_SEC = 0.01
        no_sid_context.registry.session.return_value = sess_ctx

        err_result = SimpleNamespace(
            ok=False,
            data={"file_path": "/tmp/y.py", "error": "boom"},
            duration_sec=0.25,
        )
        session.execute = AsyncMock()
        with patch("body.atomic.action_audit.asyncio.sleep", new=AsyncMock()):
            res = await ActionAuditRecorder.record(
                recorder_no_sid, definition, err_result, False
            )
            assert res is None
            params = session.execute.await_args.args[1]
            assert params["ok"] is False
            assert params["path"] == "/tmp/y.py"
            assert params["err"] == "boom"
            assert params["dur"] == 250
            meta = json.loads(params["meta"])
            assert meta["write_mode"] is False
            assert meta["session_id"] is None

    asyncio.run(run())
