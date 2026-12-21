# src/shared/infrastructure/context/database.py

"""ContextDatabase - persistence layer for context packet metadata."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from shared.infrastructure.intent.operational_config import load_operational_config
from shared.logger import getLogger


logger = getLogger(__name__)

_CFG = load_operational_config().context


# ID: 9871ed94-1611-429b-a12b-63eb65417a23
class ContextDatabase:
    """Manages database persistence for context packet metadata."""

    def __init__(self) -> None:
        self.db: AsyncSession | None = None
