from __future__ import annotations

from shared.infrastructure.database.models.knowledge import Base


# ID: 217d8bf3-6f2f-490e-820f-468e1c6bd98d
def test_Base():
    from sqlalchemy.orm import DeclarativeBase

    assert issubclass(Base, DeclarativeBase)
    assert Base.type_annotation_map is not None
    assert isinstance(Base.type_annotation_map, dict)
    values = list(Base.type_annotation_map.values())
    assert len(values) >= 1
    assert values[0] is not None


from shared.infrastructure.database.models.knowledge import Domain


# ID: a4498f25-5024-47fc-b09c-a05b73dfa56f
def test_Domain():
    domain = Domain(
        key="sales",
        title="Sales",
        description="Sales domain",
    )

    assert domain.key == "sales"
    assert domain.title == "Sales"
    assert domain.description == "Sales domain"
    assert Domain.__tablename__ == "domains"
    assert Domain.__table_args__ == ({"schema": "core"},)


from shared.infrastructure.database.models.knowledge import Symbol


# ID: f23ceccb-59c9-42e1-be2e-a445676bc27a
def test_Symbol():
    symbol = Symbol(
        symbol_path="shared.infrastructure.database.models.knowledge.Symbol",
        module="shared.infrastructure.database.models.knowledge",
        qualname="Symbol",
        kind="class",
        ast_signature="class Symbol(Base): ...",
        fingerprint="abc123",
        calls=["foo", "bar"],
    )

    assert (
        symbol.symbol_path == "shared.infrastructure.database.models.knowledge.Symbol"
    )
    assert symbol.module == "shared.infrastructure.database.models.knowledge"
    assert symbol.qualname == "Symbol"
    assert symbol.kind == "class"
    assert symbol.ast_signature == "class Symbol(Base): ..."
    assert symbol.fingerprint == "abc123"
    assert symbol.calls == ["foo", "bar"]
    assert Symbol.__tablename__ == "symbols"


from shared.infrastructure.database.models.knowledge import Capability


# ID: f19fc87a-5c27-432a-b7ac-0f595131d57f
def test_Capability():
    capability = Capability(
        name="cap_001",
        title="Sample Capability",
        owner="owner@example.com",
        domain="general",
        objective="Deliver value",
        dependencies=["cap_000"],
        tags=["core", "v1"],
    )

    assert capability.name == "cap_001"
    assert capability.title == "Sample Capability"
    assert capability.owner == "owner@example.com"
    assert capability.domain == "general"
    assert capability.objective == "Deliver value"
    assert capability.dependencies == ["cap_000"]
    assert capability.tags == ["core", "v1"]
    assert Capability.__tablename__ == "capabilities"


import uuid

from shared.infrastructure.database.models.knowledge import SymbolCapabilityLink


# ID: 06f30505-9c29-4674-90f6-f54f8f09edd2
def test_SymbolCapabilityLink():
    symbol_id = uuid.uuid4()
    capability_id = uuid.uuid4()

    link = SymbolCapabilityLink(
        symbol_id=symbol_id,
        capability_id=capability_id,
        source="manual",
        confidence=0.85,
        verified=True,
    )

    assert link.symbol_id == symbol_id
    assert link.capability_id == capability_id
    assert link.source == "manual"
    assert link.confidence == 0.85
    assert link.verified is True
    assert SymbolCapabilityLink.__tablename__ == "symbol_capability_links"
    assert SymbolCapabilityLink.__table_args__ == ({"schema": "core"},)


from shared.infrastructure.database.models.knowledge import DecoratorRegistry


# ID: 8672e2b5-5d04-4b96-aa7c-22ef5bdec032
def test_DecoratorRegistry():
    import uuid

    decorator_id = uuid.uuid4()
    registry_entry = DecoratorRegistry(
        id=decorator_id,
        decorator_name="@audit_log",
        full_syntax="@audit_log(level='INFO')",
        category="logging",
        framework="fastapi",
        purpose="Log access for auditing",
        required_for=["compliance"],
        parameters=[{"name": "level", "type": "str"}],
        is_active=True,
    )

    assert registry_entry.id == decorator_id
    assert registry_entry.decorator_name == "@audit_log"
    assert registry_entry.full_syntax == "@audit_log(level='INFO')"
    assert registry_entry.category == "logging"
    assert registry_entry.framework == "fastapi"
    assert registry_entry.purpose == "Log access for auditing"
    assert registry_entry.required_for == ["compliance"]
    assert registry_entry.parameters == [{"name": "level", "type": "str"}]
    assert registry_entry.is_active is True
    assert DecoratorRegistry.__tablename__ == "decorator_registry"
    assert DecoratorRegistry.__table_args__ == ({"schema": "core"},)


from shared.infrastructure.database.models.knowledge import SymbolDecorator


# ID: 8dbb6850-bc45-461e-bfd4-c5ed54046da5
def test_SymbolDecorator():
    symbol_id = uuid.uuid4()
    decorator_id = uuid.uuid4()

    decorator = SymbolDecorator(
        symbol_id=symbol_id,
        decorator_id=decorator_id,
        order_index=1,
        parameters={"key": "value"},
        source="inferred",
        reasoning="because",
        is_active=True,
    )

    assert decorator.symbol_id == symbol_id
    assert decorator.decorator_id == decorator_id
    assert decorator.order_index == 1
    assert decorator.parameters == {"key": "value"}
    assert decorator.source == "inferred"
    assert decorator.reasoning == "because"
    assert decorator.is_active is True
    assert SymbolDecorator.__tablename__ == "symbol_decorators"
    assert SymbolDecorator.__table_args__ == ({"schema": "core"},)
