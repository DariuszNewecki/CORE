# src/cli/resources/dev/refactor.py
"""
Autonomous refactoring command.

Wires the 'core-admin dev refactor' command to CORE's autonomous
development engine (develop_from_goal_v2). This is the operator's
entry point for letting CORE fix its own code.
"""

from __future__ import annotations

import typer
from dotenv import load_dotenv
from rich.console import Console

from cli.logic.order_question import OrderQuestion, has_terminal
from cli.utils import core_command
from shared.cli.command_meta import (
    CommandBehavior,
    CommandExposure,
    CommandLayer,
    command_meta,
)
from shared.context import CoreContext
from shared.infrastructure.config_service import ConfigService
from shared.infrastructure.database.session_manager import get_session

from .hub import app


console = Console()


@app.command("refactor")
@command_meta(
    canonical_name="dev.refactor",
    behavior=CommandBehavior.MUTATE,
    layer=CommandLayer.WILL,
    exposure=CommandExposure.GOVERNOR_ONLY,
    summary="Invoke CORE's autonomous agent loop to refactor code toward a goal.",
    dangerous=True,
)
@core_command(dangerous=True, requires_context=True)
# ID: df3bf750-e564-41cc-beb5-e6da5a97ebc1
async def dev_refactor_cmd(
    ctx: typer.Context,
    goal: str = typer.Argument(..., help="High-level refactoring goal or file path."),
    write: bool = typer.Option(
        False,
        "--write",
        help="Record the change as a Proposal for the governor to approve. "
        "Default is dry-run.",
    ),
    workflow: str = typer.Option(
        "refactor_modularity",
        "--workflow",
        help="Workflow type: refactor_modularity (dry run only), "
        "code_modification, coverage_remediation.",
    ),
) -> None:
    """
    Invoke CORE's autonomous agent loop on a refactoring goal.

    CORE will use its own sensory tools (search_vectors, lookup_symbol,
    read_file) to navigate the codebase and propose a fix — without
    being handed code directly.

    With --write, CORE first looks up facts about the order and asks an AI for
    advice. You read both and type go or no; only go starts the order. This
    needs a terminal.

    Examples:
      core-admin dev refactor "Fix logic.logging.standard_only violations"
      core-admin dev refactor "Improve modularity of executor.py"
      core-admin dev refactor "Fix issue 12: ..." --workflow code_modification --write
    """
    from will.autonomy.autonomous_developer import (
        develop_from_goal,
    )
    from will.autonomy.order_advice import NO

    if write and not has_terminal():
        console.print(
            "[red]❌ Not started: an order needs your go, and there is no terminal "
            "to ask in. Nothing was spent.[/red]"
        )
        raise typer.Exit(code=1)
    context: CoreContext = ctx.obj
    load_dotenv()
    async with get_session() as session:
        config = await ConfigService.create(session)
        if not await config.get_bool("LLM_ENABLED"):
            console.print(
                "[red]❌ LLMs are disabled (core.system_config.llm_enabled is false). "
                "Enable them with `core-admin llm-resources setup` to use autonomous development.[/red]"
            )
            raise typer.Exit(code=1)
    workflow_type = workflow
    mode = "WRITE" if write else "DRY-RUN"
    console.print(
        f"[bold cyan]🤖 CORE Autonomous Refactor[/bold cyan] ([yellow]{workflow_type}[/yellow] / {mode})"
    )
    console.print(f"[dim]Goal: {goal}[/dim]\n")
    if write:
        console.print("[dim]CORE looks up the facts and asks an AI for advice.[/dim]")
    # ADR-160 D3: --write writes nothing itself. CORE writes and checks the
    # change and records it as a Proposal pending the governor's approval; only the
    # approved Proposal is applied, as for POST /develop/goal.
    question = OrderQuestion(console)
    success, message = await develop_from_goal(
        context=context,
        goal=goal,
        workflow_type=workflow_type,
        write=write,
        task_id=None,
        ask_governor=question if write else None,
    )
    if success:
        console.print(f"\n[bold green]✅ Success:[/bold green] {message}")
    elif question.answer == NO:
        console.print("\nNot started, as you decided.")
        console.print(message.splitlines()[-1], markup=False)
    else:
        console.print(f"\n[bold red]❌ Failed:[/bold red] {message}")
        raise typer.Exit(code=1)
