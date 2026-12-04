# src/shared/infrastructure/vector/__init__.py

"""
Unified Vector Indexing Infrastructure

Provides the constitutional single source of truth for all vectorization
operations across CORE.
"""

from __future__ import annotations

# Import VectorIndexService from .vector_index_service: re-exporting it here
# made every importer of this package (its adapters included) load
# qdrant_client, about 1.5 s on every CLI start.
