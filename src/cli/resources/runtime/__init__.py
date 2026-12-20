# src/cli/resources/runtime/__init__.py
"""Runtime resource — live state and health of the running CORE system."""

from __future__ import annotations

from . import models, sandbox_check, spend, status  # register the commands
from .health import runtime_app


app = runtime_app
