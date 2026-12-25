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
