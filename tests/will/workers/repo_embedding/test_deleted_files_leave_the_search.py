"""A file that is gone is no longer found by a search after the next round."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as qm

from will.workers.repo_embedding.repo_embedder_workers import RepoEmbedderWorker


COLLECTION = "core-docs"


class _Qdrant:
    """CORE's client calls on a real in-memory Qdrant."""

    def __init__(self) -> None:
        self.client = AsyncQdrantClient(":memory:")
        self.scrolls = 0

    async def list_collections(self) -> list[str]:
        return [c.name for c in (await self.client.get_collections()).collections]

    async def scroll_all_points(self, **kwargs: Any) -> list[Any]:
        self.scrolls += 1
        kwargs["limit"] = kwargs.pop("page_size")
        return (await self.client.scroll(**kwargs))[0]

    async def found(self) -> set[str]:
        hits = await self.client.query_points(COLLECTION, query=[1.0, 0.0], limit=50)
        return {h.payload["item_id"] for h in hits.points}


class _Artifacts:
    def __init__(self, *files: str) -> None:
        self.files = {COLLECTION: set(files)} if files else {}

    async def fetch_indexed_files(self) -> dict[str, set[str]]:
        return {name: set(files) for name, files in self.files.items()}


@pytest.fixture
async def qdrant() -> _Qdrant:
    made = _Qdrant()
    await made.client.create_collection(
        COLLECTION, qm.VectorParams(size=2, distance=qm.Distance.COSINE)
    )
    entries = [
        ("docs/kept.md", "docs/kept.md::chunk::0"),
        ("docs/gone.md", "docs/gone.md::chunk::0"),
        ("docs/gone.md", "docs/gone.md::chunk::1"),
        ("docs/new.md", "docs/new.md::chunk::0"),
        ("docs/other.md", "written by something else"),
    ]
    await made.client.upsert(
        COLLECTION,
        [
            qm.PointStruct(
                id=i, vector=[1.0, 0.1 * i], payload={"file_path": f, "item_id": item}
            )
            for i, (f, item) in enumerate(entries)
        ],
    )
    return made


def _worker(root: Path) -> Any:
    docs = root / "docs"
    docs.mkdir()
    (docs / "new.md").write_text("on disk, not in the index yet", encoding="utf-8")
    worker = RepoEmbedderWorker(cognitive_service=SimpleNamespace())
    worker._repo_root = root
    return worker


KEPT = {
    "docs/kept.md::chunk::0",
    "docs/new.md::chunk::0",
    "written by something else",
}


async def test_a_deleted_file_is_no_longer_found(
    qdrant: _Qdrant, tmp_path: Path
) -> None:
    worker = _worker(tmp_path)
    await worker._remove_deleted_files(_Artifacts("docs/kept.md"), qdrant)
    assert await qdrant.found() == KEPT


async def test_it_reads_the_collection_only_when_the_files_changed(
    qdrant: _Qdrant, tmp_path: Path
) -> None:
    worker = _worker(tmp_path)
    artifacts = _Artifacts("docs/kept.md")
    await worker._remove_deleted_files(artifacts, qdrant)
    await worker._remove_deleted_files(artifacts, qdrant)
    assert qdrant.scrolls == 1
    artifacts.files[COLLECTION].add("docs/new.md")
    await worker._remove_deleted_files(artifacts, qdrant)
    assert qdrant.scrolls == 2


async def test_an_empty_index_removes_nothing(qdrant: _Qdrant, tmp_path: Path) -> None:
    await _worker(tmp_path)._remove_deleted_files(_Artifacts(), qdrant)
    assert len(await qdrant.found()) == 5
