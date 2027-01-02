# src/cli/resources/runtime/status.py
"""
``core-admin runtime status`` — one screen: last merge, what is live, what
waits on the governor (one-path flow, governor ruling 2026-10-12).

Reads the post-merge runner's status file (written by core-pipeline as
core-runner, world-readable), GitHub's open pull requests into main, and
CORE's own API for what waits for the governor (`GET /v1/waiting`), the text of
the inbox items and the day's thesis line.
Read-only; any source that cannot be reached is shown as unavailable, never
guessed.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from cli.utils import async_command
from shared.infrastructure.pipeline_status import PIPELINE_STATUS
from shared.models.could_not_solve import could_not_solve_text

from .health import runtime_app


console = Console()

GITHUB_REPO = "DariuszNewecki/CORE"
API = "http://127.0.0.1:8000"


async def _get(client: httpx.AsyncClient, url: str) -> Any:
    try:
        response = await client.get(url, timeout=10)
        response.raise_for_status()
        return response.json()
    except Exception:
        return None


def _short(sha: object) -> str:
    return str(sha)[:12] if sha else "-"


def _thesis_line(thesis: Any) -> str:
    """The governor's daily line, with any broken rule after it."""
    if not isinstance(thesis, dict):
        return "not measured yet, or unavailable"
    line = str(thesis.get("line", ""))
    broken = [b.get("measure") for b in thesis.get("breaches") or []]
    if broken:
        line += " — BROKEN: " + ", ".join(str(b) for b in broken)
    if thesis.get("unavailable"):
        line += f" ({len(thesis['unavailable'])} source(s) unreadable)"
    return line


def _waiting_count(waiting: Any, kind: str) -> str:
    """How many of *kind* wait, as `GET /v1/waiting` counts them."""
    if not isinstance(waiting, dict):
        return "unavailable"
    for source in waiting["sources"]:
        if source["kind"] == kind and not source["readable"]:
            return f"unavailable: {source['reason']}"
    return str(waiting["counts"][kind])


def _inbox_lines(items: list[dict[str, Any]]) -> list[str]:
    """What waits for the governor: for whom it is work, and how to close it."""
    lines: list[str] = []
    for item in items:
        payload = item.get("payload") or {}
        who = "a fix can solve it" if item.get("for_lane") else "only for you"
        copies = item.get("copies") or 1
        times = f", {copies} copies" if copies > 1 else ""
        lines.append(
            f"  [bold]{escape(str(item.get('subject')))}[/bold] ({who}{times})"
        )
        if message := payload.get("message"):
            lines.append(f"    {escape(str(message))}")
        if tries := could_not_solve_text(payload):
            lines.extend(f"    {escape(line)}" for line in tries.splitlines())
        if command := item.get("close_command"):
            lines.append(f"    [dim]close: {escape(command)}[/dim]")
    return lines


@runtime_app.command("status")
@async_command
# ID: 3bfc24c0-725d-4389-8603-68920c3bce58
async def status_cmd(
    status_file: Path = typer.Option(PIPELINE_STATUS, "--status-file"),
    repo: str = typer.Option(GITHUB_REPO, "--repo"),
    api: str = typer.Option(API, "--api"),
) -> None:
    """Last merge, what applied and deployed, and what waits on the governor."""
    pipeline: dict[str, Any] = {}
    if status_file.is_file():
        pipeline = json.loads(status_file.read_text(encoding="utf-8"))
    async with httpx.AsyncClient() as client:
        prs = await _get(
            client, f"https://api.github.com/repos/{repo}/pulls?base=main&state=open"
        )
        waiting = await _get(client, f"{api}/v1/waiting")
        lane = await _get(client, f"{api}/v1/lane?limit=10000")
        thesis = await _get(client, f"{api}/v1/thesis")

    last = pipeline.get("last") or {}
    table = Table(title="CORE", show_header=False)
    table.add_column("what")
    table.add_column("state")
    table.add_row("live commit", _short(pipeline.get("live")))
    table.add_row("main", _short(pipeline.get("main_head")))
    table.add_row("runner", str(pipeline.get("state", "no status file")))
    if last:
        detail = last.get("what") or ""
        table.add_row(
            "last merge",
            f"{_short(last.get('sha'))} {last.get('result', '')} {detail}".strip(),
        )
        if last.get("issue"):
            table.add_row("issue", str(last["issue"]))
    table.add_section()
    table.add_row(
        "PRs waiting for your merge",
        str(len(prs)) if isinstance(prs, list) else "unavailable",
    )
    for kind in ("proposal", "finding", "order", "promotion"):
        table.add_row(f"{kind}s waiting for you", _waiting_count(waiting, kind))
    table.add_section()
    table.add_row("thesis", _thesis_line(thesis))
    console.print(table)
    if isinstance(prs, list):
        for pr in prs[:10]:
            console.print(f"  #{pr.get('number')} {pr.get('title')}")
    if isinstance(lane, dict):
        for line in _inbox_lines(lane.get("findings") or []):
            console.print(line, soft_wrap=True, highlight=False)
