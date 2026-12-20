# src/cli/resources/runtime/models.py
"""
``core-admin runtime models`` — which model each cognitive role calls.

Reads CORE's API (``GET /v1/status/models``): per role, the resource CORE
tries first, its model, where it runs, why it was chosen, and the
fallbacks. Read-only; without a running API it says so.
"""

from __future__ import annotations

from typing import Any

import httpx
import typer
from rich.console import Console
from rich.table import Table

from cli.utils import async_command

from .health import runtime_app
from .status import API


console = Console()


# ID: 9cc7b9ee-4b7a-4970-b07c-88c42f589f84
def render_models(models: dict[str, Any]) -> None:
    """Print the operating mode and one row per role."""
    console.print(f"[bold]Operating mode:[/bold] {models.get('operating_mode') or '?'}")
    table = Table(box=None, header_style="bold")
    for name in (
        "Role",
        "Model",
        "Resource",
        "Where",
        "Endpoint",
        "Chosen by",
        "Fallbacks",
    ):
        table.add_column(name)
    for r in models.get("roles") or []:
        if r.get("resource") is None:
            table.add_row(r["role"], "[red]none[/red]", "", "", "", "", "")
            continue
        table.add_row(
            r["role"],
            r.get("model") or "?",
            r["resource"],
            r.get("locality") or "?",
            r.get("endpoint") or "?",
            r.get("selected_by") or "",
            ", ".join(r.get("fallbacks") or []) or "-",
        )
    console.print(table)


@runtime_app.command("models")
@async_command
# ID: c91c4261-f2dd-4e72-86a2-2f4184ff9791
async def models_cmd(api: str = typer.Option(API, "--api")) -> None:
    """Which model each cognitive role calls, and where it runs."""
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(f"{api}/v1/status/models", timeout=30)
            response.raise_for_status()
            models = response.json()
    except Exception as exc:
        console.print(f"[red]CORE's API could not be reached: {exc}[/red]")
        raise typer.Exit(1)
    render_models(models)
