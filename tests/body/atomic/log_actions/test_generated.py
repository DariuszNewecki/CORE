from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from body.atomic.log_actions import action_maintain_log_partitions
from shared.context import CoreContext
from shared.governance_token import authorize_execution


# ID: f962e2b3-68e8-4aa2-ac9b-ad42173d2cc8
def test_action_maintain_log_partitions():
    core_context = MagicMock(spec=CoreContext)

    # --- Path 1: dry-run (write=False) returns planned partitions, no DB touched ---
    with authorize_execution("log.maintain_partitions"):
        result = asyncio.run(
            action_maintain_log_partitions(core_context, write=False, advance_months=2)
        )

    assert result.action_id == "log.maintain_partitions"
    assert result.ok is True
    assert result.data["dry_run"] is True
    assert result.data["advance_months"] == 2
    assert len(result.data["planned"]) == 2
    assert all(p.startswith("core.llm_exchange_log_") for p in result.data["planned"])
    assert isinstance(result.duration_sec, float)

    # --- Path 2: write=True, partitions already exist -> skipped, ok True ---
    existing_result = MagicMock()
    existing_result.first.return_value = (1,)

    session_exists = AsyncMock()
    session_exists.execute = AsyncMock(return_value=existing_result)
    session_exists.commit = AsyncMock()

    class _SessionCtxExists:
        async def __aenter__(self):
            return session_exists

        async def __aexit__(self, *exc):
            return False

    with patch("body.atomic.log_actions.get_session", return_value=_SessionCtxExists()):
        with authorize_execution("log.maintain_partitions"):
            result_skip = asyncio.run(
                action_maintain_log_partitions(
                    core_context, write=True, advance_months=1
                )
            )

    assert result_skip.action_id == "log.maintain_partitions"
    assert result_skip.ok is True
    assert result_skip.data["dry_run"] is False
    assert len(result_skip.data["skipped"]) == 1
    assert result_skip.data["created"] == []
    assert result_skip.data["errors"] == []
    session_exists.commit.assert_not_awaited()

    # --- Path 3: write=True, partition missing -> created, ok True ---
    missing_result = MagicMock()
    missing_result.first.return_value = None

    session_create = AsyncMock()
    session_create.execute = AsyncMock(return_value=missing_result)
    session_create.commit = AsyncMock()

    class _SessionCtxCreate:
        async def __aenter__(self):
            return session_create

        async def __aexit__(self, *exc):
            return False

    with patch("body.atomic.log_actions.get_session", return_value=_SessionCtxCreate()):
        with authorize_execution("log.maintain_partitions"):
            result_create = asyncio.run(
                action_maintain_log_partitions(
                    core_context, write=True, advance_months=1
                )
            )

    assert result_create.ok is True
    assert len(result_create.data["created"]) == 1
    assert result_create.data["skipped"] == []
    assert result_create.data["errors"] == []
    session_create.commit.assert_awaited_once()

    # --- Path 4: write=True, DB error -> errors recorded, ok False ---
    session_err = AsyncMock()
    session_err.execute = AsyncMock(side_effect=RuntimeError("db down"))
    session_err.commit = AsyncMock()

    class _SessionCtxErr:
        async def __aenter__(self):
            return session_err

        async def __aexit__(self, *exc):
            return False

    with patch("body.atomic.log_actions.get_session", return_value=_SessionCtxErr()):
        with authorize_execution("log.maintain_partitions"):
            result_err = asyncio.run(
                action_maintain_log_partitions(
                    core_context, write=True, advance_months=1
                )
            )

    assert result_err.ok is False
    assert result_err.data["created"] == []
    assert result_err.data["skipped"] == []
    assert len(result_err.data["errors"]) == 1
    assert "db down" in result_err.data["errors"][0]


from body.atomic.log_actions import action_archive_log_partitions


# ID: 8a1ece42-3b05-4be7-b052-4240d28644c8
def test_action_archive_log_partitions():
    async def _run_all():
        def _make_session(attached_names):
            session = MagicMock()
            rows_mock = MagicMock()
            rows_mock.fetchall.return_value = [(n,) for n in attached_names]
            session.execute = AsyncMock(return_value=rows_mock)
            session.commit = AsyncMock()
            session.rollback = AsyncMock()
            return session

        def _make_session_cm(session):
            cm = MagicMock()
            cm.__aenter__ = AsyncMock(return_value=session)
            cm.__aexit__ = AsyncMock(return_value=False)
            return cm

        # -----------------------------------------------------------
        # 1. DRY RUN: retention_months passed explicitly, no DDL.
        # -----------------------------------------------------------
        with patch("body.atomic.log_actions._cutoff_month", return_value=(2025, 1)):
            dry_session = _make_session(
                [
                    "llm_exchange_log_2024_01",
                    "llm_exchange_log_2024_05",
                    "llm_exchange_log_2025_01",
                    "not_a_partition_name",
                ]
            )
            with patch(
                "body.atomic.log_actions.get_session",
                return_value=_make_session_cm(dry_session),
            ):
                with authorize_execution("log.archive_partitions"):
                    res = await action_archive_log_partitions(
                        MagicMock(), write=False, retention_months=3
                    )

        assert res.action_id == "log.archive_partitions"
        assert res.ok is True
        assert res.data["dry_run"] is True
        assert res.data["retention_months"] == 3
        assert res.data["cutoff"] == "2025-01"
        assert res.data["candidates"] == [
            "llm_exchange_log_2024_01",
            "llm_exchange_log_2024_05",
        ]
        assert res.data["candidate_count"] == 2
        dry_session.execute.assert_awaited_once()
        dry_session.commit.assert_not_awaited()

        # -----------------------------------------------------------
        # 2. retention_months=None -> read via _read_retention_months_from_db
        # -----------------------------------------------------------
        with patch("body.atomic.log_actions._cutoff_month", return_value=(2025, 1)):
            db_session = _make_session(["llm_exchange_log_2024_01"])
            with (
                patch(
                    "body.atomic.log_actions._read_retention_months_from_db",
                    new=AsyncMock(return_value=2),
                ) as mock_read,
                patch(
                    "body.atomic.log_actions.get_session",
                    return_value=_make_session_cm(db_session),
                ),
            ):
                with authorize_execution("log.archive_partitions"):
                    res2 = await action_archive_log_partitions(MagicMock(), write=False)

        mock_read.assert_awaited_once()
        assert res2.data["retention_months"] == 2
        assert res2.data["dry_run"] is True

        # -----------------------------------------------------------
        # 3. WRITE PATH: successful archive of candidates.
        # -----------------------------------------------------------
        with patch("body.atomic.log_actions._cutoff_month", return_value=(2025, 1)):
            write_session = _make_session(
                ["llm_exchange_log_2024_01", "llm_exchange_log_2024_02"]
            )
            with patch(
                "body.atomic.log_actions.get_session",
                return_value=_make_session_cm(write_session),
            ):
                with authorize_execution("log.archive_partitions"):
                    res3 = await action_archive_log_partitions(
                        MagicMock(), write=True, retention_months=3
                    )

        assert res3.action_id == "log.archive_partitions"
        assert res3.ok is True
        assert res3.data["dry_run"] is False
        assert res3.data["archived"] == [
            "llm_exchange_log_2024_01",
            "llm_exchange_log_2024_02",
        ]
        assert res3.data["archived_count"] == 2
        assert res3.data["error_count"] == 0
        assert res3.data["errors"] == []
        # commit: once for CREATE SCHEMA, once per archived candidate.
        assert write_session.commit.await_count == 1 + len(res3.data["archived"])
        write_session.rollback.assert_not_awaited()

        # -----------------------------------------------------------
        # 4. WRITE PATH ERROR: detach fails -> rollback, error recorded, ok False.
        # -----------------------------------------------------------
        with patch("body.atomic.log_actions._cutoff_month", return_value=(2025, 1)):
            err_session = MagicMock()
            rows_mock = MagicMock()
            rows_mock.fetchall.return_value = [("llm_exchange_log_2024_01",)]
            err_session.commit = AsyncMock()
            err_session.rollback = AsyncMock()

            async def _patched_execute(stmt, *a, **kw):
                if _patched_execute.calls == 0:
                    _patched_execute.calls += 1
                    return rows_mock
                if _patched_execute.calls == 1:
                    _patched_execute.calls += 1
                    return MagicMock()
                raise RuntimeError("detach failed")

            _patched_execute.calls = 0
            err_session.execute = AsyncMock(side_effect=_patched_execute)

            with patch(
                "body.atomic.log_actions.get_session",
                return_value=_make_session_cm(err_session),
            ):
                with authorize_execution("log.archive_partitions"):
                    res4 = await action_archive_log_partitions(
                        MagicMock(), write=True, retention_months=3
                    )

        assert res4.action_id == "log.archive_partitions"
        assert res4.ok is False
        assert res4.data["dry_run"] is False
        assert res4.data["archived_count"] == 0
        assert res4.data["archived"] == []
        assert res4.data["error_count"] == 1
        assert any("detach failed" in e for e in res4.data["errors"])
        err_session.rollback.assert_awaited()

    asyncio.run(_run_all())
