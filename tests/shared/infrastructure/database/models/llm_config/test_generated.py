from __future__ import annotations

from shared.infrastructure.database.models.llm_config import RoleResourceAssignment


# ID: 618bc34b-1511-4d1b-b823-8c8cd226ddac
def test_RoleResourceAssignment():
    assignment = RoleResourceAssignment(
        role="analyst",
        resource="gpt-4o",
        priority=1,
        is_active=True,
    )

    assert assignment.role == "analyst"
    assert assignment.resource == "gpt-4o"
    assert assignment.priority == 1
    assert assignment.is_active is True
    assert RoleResourceAssignment.__tablename__ == "role_resource_assignments"
    assert RoleResourceAssignment.__table_args__ == ({"schema": "core"},)
