from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from body.atomic.document.gap_analysis_action import action_run_gap_analysis
from body.services.grc.catalog_resolver import CatalogPublicationUnknownError
from shared.governance_token import authorize_execution


def _verdicts(status_list):
    return [SimpleNamespace(status=SimpleNamespace(value=s)) for s in status_list]


# ID: d9bf57fe-ee3c-4e92-af16-1a7f364c4f1c
def test_action_run_gap_analysis(tmp_path):
    # ------------------------------------------------------------------
    # 1. Relative corpus_root without core_context -> raises ValueError
    # ------------------------------------------------------------------
    with authorize_execution("document.gap_analysis"):
        with pytest.raises(ValueError):
            asyncio.run(
                action_run_gap_analysis(
                    corpus_root="relative/corpus",
                    catalog_names=["cat_a"],
                    core_context=None,
                )
            )

    # ------------------------------------------------------------------
    # 2. discover_published_catalogs raises CatalogPublicationUnknownError
    #    -> early return ok=False with error message
    # ------------------------------------------------------------------
    with authorize_execution("document.gap_analysis"):
        with patch(
            "body.atomic.document.gap_analysis_action.discover_published_catalogs",
            side_effect=CatalogPublicationUnknownError("status unknown"),
        ):
            res = asyncio.run(action_run_gap_analysis(corpus_root=str(tmp_path)))
    assert res.ok is False
    assert res.data["error"] == "status unknown"
    assert res.data["corpus_root"] == str(tmp_path)
    assert res.data["catalog_root"] == ""

    # ------------------------------------------------------------------
    # 3. No active catalogs -> early return ok=False
    # ------------------------------------------------------------------
    with authorize_execution("document.gap_analysis"):
        with patch(
            "body.atomic.document.gap_analysis_action.discover_published_catalogs",
            return_value={},
        ):
            res = asyncio.run(action_run_gap_analysis(corpus_root=str(tmp_path)))
    assert res.ok is False
    assert res.data["error"] == "No catalogs available at the configured catalog_root."

    # ------------------------------------------------------------------
    # 4. Explicit catalog_names: one catalog fails (caught), one succeeds
    # ------------------------------------------------------------------
    available = {"cat_a": Path("/c/a"), "cat_b": Path("/c/b")}
    verdicts_a = _verdicts(["satisfied", "deficient", "not_covered", "satisfied"])

    service_instance = MagicMock()
    service_instance.run = AsyncMock(return_value=verdicts_a)

    with authorize_execution("document.gap_analysis"):
        with (
            patch(
                "body.atomic.document.gap_analysis_action.discover_catalogs",
                return_value=available,
            ),
            patch(
                "body.atomic.document.gap_analysis_action.load_catalog",
                side_effect=[RuntimeError("boom"), ["rule1"]],
            ),
            patch(
                "body.atomic.document.gap_analysis_action.DocumentCorpusAnalysisService",
                return_value=service_instance,
            ),
        ):
            res = asyncio.run(
                action_run_gap_analysis(
                    corpus_root=str(tmp_path),
                    catalog_names=["cat_a", "cat_b"],
                )
            )

    assert res.ok is True
    assert res.data["catalogs_run"] == ["cat_b"]
    assert res.data["total_requirements"] == 4
    assert res.data["satisfied"] == 2
    assert res.data["deficient"] == 1
    assert res.data["not_covered"] == 1
    assert res.data["needs_human"] == 0
    assert res.data["not_applicable"] == 0
    assert res.data["covered_unauthoritatively"] == 0
    assert res.data["unavailable"] == 0
    assert service_instance.run.await_count == 1
    assert res.impact is not None

    # ------------------------------------------------------------------
    # 5. Existing catalogs + write=True without core_context -> raises
    #    ValueError after a successful catalog run
    # ------------------------------------------------------------------
    service_instance2 = MagicMock()
    service_instance2.run = AsyncMock(return_value=verdicts_a)

    with authorize_execution("document.gap_analysis"):
        with (
            patch(
                "body.atomic.document.gap_analysis_action.discover_catalogs",
                return_value={"cat_b": Path("/c/b")},
            ),
            patch(
                "body.atomic.document.gap_analysis_action.load_catalog",
                return_value=["rule1"],
            ),
            patch(
                "body.atomic.document.gap_analysis_action.DocumentCorpusAnalysisService",
                return_value=service_instance2,
            ),
        ):
            with pytest.raises(ValueError):
                asyncio.run(
                    action_run_gap_analysis(
                        corpus_root=str(tmp_path),
                        catalog_names=["cat_b"],
                        write=True,
                        core_context=None,
                    )
                )

    # ------------------------------------------------------------------
    # 6. Relative path resolved via core_context + write path invokes
    #    _write_report with the file handler
    # ------------------------------------------------------------------
    repo_path = Path("/repo")
    file_handler = MagicMock()
    file_handler.repo_path = repo_path
    core_context = MagicMock()
    core_context.file_handler = file_handler

    service_instance3 = MagicMock()
    service_instance3.run = AsyncMock(return_value=_verdicts(["satisfied"]))

    with authorize_execution("document.gap_analysis"):
        with (
            patch(
                "body.atomic.document.gap_analysis_action.discover_catalogs",
                return_value={"cat_b": Path("/c/b")},
            ),
            patch(
                "body.atomic.document.gap_analysis_action.load_catalog",
                return_value=["rule1"],
            ),
            patch(
                "body.atomic.document.gap_analysis_action.DocumentCorpusAnalysisService",
                return_value=service_instance3,
            ),
            patch(
                "body.atomic.document.gap_analysis_action._write_report",
                MagicMock(),
            ) as mock_write_report,
        ):
            res = asyncio.run(
                action_run_gap_analysis(
                    corpus_root="docs/my_corpus",
                    catalog_names=["cat_b"],
                    write=True,
                    core_context=core_context,
                )
            )

    assert res.ok is True
    assert res.data["corpus_root"] == str(repo_path / "docs/my_corpus")
    assert res.data["catalogs_run"] == ["cat_b"]
    assert res.data["satisfied"] == 1
    mock_write_report.assert_called_once()
