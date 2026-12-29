from __future__ import annotations

import pytest


conformance = pytest.importorskip("mind.engine_api.conformance")
ConformanceProblem = conformance.ConformanceProblem


# ID: 7be6a14e-f894-4691-9b5e-f807b17c8f95
def test_ConformanceProblem():
    problem = ConformanceProblem(
        rule="no_run_method", message="Engine lacks a run() method"
    )
    assert problem.rule == "no_run_method"
    assert problem.message == "Engine lacks a run() method"
    assert str(problem) == "no_run_method: Engine lacks a run() method"


from unittest.mock import patch


# ID: 197156b0-203c-4978-b139-d20de13ad146
def test_check_engine():
    import importlib
    import sys

    conformance = sys.modules.get("mind.engine_api.conformance")
    if conformance is None:
        conformance = importlib.import_module("mind.engine_api.conformance")

    check_engine = conformance.check_engine
    ConformanceProblem = conformance.ConformanceProblem

    # ID: ae26483a-24e2-4251-8fc7-c5530e50fa06
    class FakeEngine:
        pass

    FakeEngine.__module__ = "mind.logic.engines.fake_engine"

    with (
        patch("mind.engine_api.conformance.declaration_problems", return_value=[]),
        patch("mind.engine_api.conformance.api_version_problem", return_value=None),
        patch("mind.engine_api.conformance.engine_id_of", return_value="fake_engine"),
        patch("mind.engine_api.conformance.d6_problems", return_value=[]),
    ):
        problems = check_engine(FakeEngine)

    assert problems == []
    assert isinstance(problems, list)

    with (
        patch(
            "mind.engine_api.conformance.declaration_problems",
            return_value=["missing method"],
        ),
        patch(
            "mind.engine_api.conformance.api_version_problem",
            return_value="bad version",
        ),
        patch("mind.engine_api.conformance.engine_id_of", return_value="fake_engine"),
        patch("mind.engine_api.conformance.d6_problems", return_value=["d6 issue"]),
    ):
        problems = check_engine(FakeEngine)

    assert len(problems) == 3
    assert all(isinstance(p, ConformanceProblem) for p in problems)


import pytest


# ID: b2b4da50-41eb-4ce2-9d54-2c954a846645
def test_engine_id_collisions():
    conformance = pytest.importorskip("mind.engine_api.conformance")
    engine_id_collisions = conformance.engine_id_collisions
    from mind.logic.engines.registry import DuplicateEngineIdError

    # ID: 662d9108-cd8e-4aa4-8ece-ff2d6e27a87c
    def raise_collision():
        raise DuplicateEngineIdError("duplicate engine id: foo")

    with patch(
        "mind.logic.engines.registry.EngineRegistry._discover_engines",
        side_effect=raise_collision,
    ) as mock_discover:
        result = engine_id_collisions()

    assert result == ["duplicate engine id: foo"]
    mock_discover.assert_called_once()


from mind.engine_api.conformance import record_catalog_collisions


# ID: 6ad67175-0b7e-4714-8b13-3480979d298a
def test_record_catalog_collisions():
    from mind.logic.engines.registry import DuplicateRecordCatalogIdError

    with patch(
        "mind.logic.engines.registry.EngineRegistry.record_catalogs",
        side_effect=DuplicateRecordCatalogIdError("duplicate record catalog id"),
    ):
        result = record_catalog_collisions()

    assert result == ["duplicate record catalog id"]
