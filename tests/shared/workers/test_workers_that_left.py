"""Five workers and one action left CORE on 2027-01-02.

CORE runs without them, and a project whose own files still name them keeps
working until 4.0.
"""

from __future__ import annotations

import importlib
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import yaml
from sqlalchemy import text

from body.autonomy.audit_analyzer import _load_remediation_map
from body.services.service_registry import service_registry
from body.services.worker_registry_service import WorkerRegistryService
from cli.commands.daemon import DISCOVERY_SKIP_INACTIVE, discovery_decision
from shared.infrastructure.database.session_manager import get_session
from shared.infrastructure.intent.operational_config import (
    OperationalConfig,
    _load_from_sec,
)
from shared.workers.schedule import load_worker_schedule_state


_WORKERS = Path(__file__).resolve().parents[3] / ".intent" / "workers"
_LEFT = {
    "audit_ingest_worker": "c70004f6-5aa2-40a1-98b9-b703ea93facf",
    "quality_ingest_worker": "b39a7ea4-0484-4308-9901-f3da560eef76",
    "prompt_extractor_worker": "b2c3d4e5-f6a7-8901-bcde-f12345678901",
    "prompt_artifact_writer": "c3d4e5f6-a7b8-9012-cdef-123456789012",
    "call_site_rewriter": "d4e5f6a7-b8c9-0123-defa-234567890123",
}


def test_every_declared_worker_can_be_loaded() -> None:
    declarations = {p.stem: yaml.safe_load(p.read_text()) for p in _WORKERS.glob("*")}
    assert not _LEFT.keys() & declarations.keys()
    assert declarations["audit_sensor_ai"]["metadata"]["status"] == "active"
    assert declarations["document_corpus_sensor"]["metadata"]["status"] == "paused"
    for stem, declaration in declarations.items():
        if declaration["metadata"]["status"] == "active":
            impl = declaration["implementation"]
            module = importlib.import_module(impl["module"])
            assert hasattr(module, impl["class"]), stem


@pytest.mark.integration
async def test_the_silent_worker_check_does_not_report_them() -> None:
    service_registry.prime(get_session)
    sensor = yaml.safe_load((_WORKERS / "audit_sensor_ai.yaml").read_text())
    present = sensor["identity"]["uuid"]
    async with get_session() as session:
        for name, worker in {**_LEFT, "audit_sensor_ai": present}.items():
            await session.execute(
                text(
                    "INSERT INTO core.worker_registry (worker_uuid, worker_name,"
                    "  worker_class, phase, last_heartbeat)"
                    " VALUES (:w, :n, 'acting', 'audit',"
                    "  now() - interval '9 days')"
                    " ON CONFLICT (worker_uuid) DO UPDATE"
                    "  SET last_heartbeat = excluded.last_heartbeat"
                ),
                {"w": worker, "n": name},
            )
        await session.commit()
    schedule = load_worker_schedule_state()
    silent = await WorkerRegistryService().fetch_stale_workers_with_schedules(
        thresholds=schedule.thresholds,
        active_uuids=schedule.active_uuids,
        fallback_sec=schedule.fallback_sec,
    )
    reported = {str(row["worker_uuid"]) for row in silent}
    assert present in reported
    assert not reported & set(_LEFT.values())


@pytest.mark.parametrize(
    "module",
    [
        "will.workers.audit_ingest_worker",
        "will.workers.quality_ingest_worker",
        "will.workers.prompt_extractor_worker",
        "body.workers.prompt_artifact_writer",
        "body.workers.call_site_rewriter",
    ],
)
def test_a_project_that_still_declares_one_is_not_troubled(module: str) -> None:
    declaration = {
        "metadata": {"id": "workers.old", "status": "active"},
        "identity": {"uuid": _LEFT[module.rsplit(".", 1)[1]]},
        "implementation": {"module": module, "class": "Gone"},
    }
    assert discovery_decision(declaration, only=None) == (
        DISCOVERY_SKIP_INACTIVE,
        "status=removed",
    )
    repo = MagicMock()
    repo.list_workers.return_value = ["old"]
    repo.load_worker.return_value = declaration
    assert not load_worker_schedule_state(intent_repo=repo).active_uuids


def test_a_config_with_the_old_names_loads() -> None:
    config = _load_from_sec(
        {
            "workers": {
                "call_site_rewriter": {"claim_limit": 50},
                "prompt_artifact_writer": {"claim_limit": 25},
                "prompt_extractor": {"claim_limit": 25, "context_lines": 40},
                "violation_executor": {"claim_limit": 7},
            }
        },
        OperationalConfig,
    )
    assert config.workers.violation_executor.claim_limit == 7


def test_a_repair_map_with_the_old_action_loads_without_that_entry(
    tmp_path: Path,
) -> None:
    repair_map = tmp_path / "auto_remediation.yaml"
    entry = {"confidence": 0.9, "status": "ACTIVE", "description": ""}
    repair_map.write_text(
        yaml.safe_dump(
            {
                "mappings": {
                    "a.rule": {**entry, "action": "remediate.cognitive_role"},
                    "another.rule": {**entry, "action": "fix.format"},
                }
            }
        )
    )
    paths = MagicMock(
        remediation_map_path=repair_map, governance_config_path=tmp_path / "none"
    )
    assert set(_load_remediation_map(paths)) == {"another.rule"}
