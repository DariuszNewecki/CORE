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
