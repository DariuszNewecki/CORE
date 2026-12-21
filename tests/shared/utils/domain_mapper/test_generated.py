from __future__ import annotations

from shared.utils.domain_mapper import map_module_to_domain


# ID: 04326199-7b85-4c64-82ee-6ef3b211d2c7
def test_map_module_to_domain():
    assert map_module_to_domain("will.autonomy.planner") == "autonomy"
    assert map_module_to_domain("will.agents.executor") == "autonomy"
    assert map_module_to_domain("body.crate_processing.parser") == "crate_processing"
    assert map_module_to_domain("mind.governance.policy") == "governance"
    assert map_module_to_domain("body.introspection.graph") == "introspection"
    assert map_module_to_domain("body.maintenance.migrations") == "maintenance"
    assert map_module_to_domain("body.cli.commands") == "operations"
    assert map_module_to_domain("shared.utils.domain_mapper") == "operations"
    assert (
        map_module_to_domain("body.project_lifecycle.bootstrap") == "project_lifecycle"
    )
    assert map_module_to_domain("body.quality.linter") == "quality"
    assert map_module_to_domain("body.self_healing.test_gen") == "self_healing"
    assert map_module_to_domain("unknown.module") == "operations"
