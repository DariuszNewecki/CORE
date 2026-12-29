# src/shared/infrastructure/context/providers/__init__.py

"""Context Providers.

Data sources for context building:
- DB: Symbol metadata from PostgreSQL
- Vectors: Semantic search via Qdrant
- AST: Lightweight signature extraction
- Available code: the interfaces a source file can use, read with ast
"""

from __future__ import annotations

from .ast import ASTProvider
from .db import DBProvider
from .vectors import VectorProvider


__all__ = ["ASTProvider", "DBProvider", "VectorProvider"]
