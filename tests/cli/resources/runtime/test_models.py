# tests/cli/resources/runtime/test_models.py

"""`core-admin runtime models` rendering."""

from __future__ import annotations

from io import StringIO
from unittest.mock import patch

from rich.console import Console

from cli.resources.runtime import models as models_module


_MODELS = {
    "operating_mode": "hybrid",
    "roles": [
        {
            "role": "ConstitutionalCoherenceAnalyst",
            "resource": "ollama",
            "model": "phi4",
            "locality": "local",
            "endpoint": "http://192.168.20.9:11434",
            "selected_by": "assignment",
            "assigned": "ollama",
            "fallbacks": ["deepseek"],
        },
        {
            "role": "Vision",
            "resource": None,
            "model": None,
            "locality": None,
            "endpoint": None,
            "selected_by": None,
            "assigned": None,
            "fallbacks": [],
        },
    ],
}


# ID: b7d7fa3c-6001-4c7e-81af-db69702c8722
def test_render_models_shows_model_endpoint_and_missing_role() -> None:
    captured = StringIO()
    with patch.object(
        models_module, "console", Console(file=captured, no_color=True, width=220)
    ):
        models_module.render_models(_MODELS)
    out = captured.getvalue()
    assert "Operating mode: hybrid" in out
    assert "ConstitutionalCoherenceAnalyst" in out
    assert "phi4" in out
    assert "http://192.168.20.9:11434" in out
    assert "deepseek" in out
    assert "Vision" in out and "none" in out
