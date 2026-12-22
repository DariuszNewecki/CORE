# src/cli/utils/decorators.py
"""
Constitutional CLI Decorators.

Provides the @core_command and @async_command wrappers which manage
the asyncio lifecycle, JIT service injection, and database teardown.
"""

from __future__ import annotations

import asyncio
import functools
import inspect
import sys
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, ParamSpec, TypeVar, cast

import typer
from rich.console import Console

from shared.action_types import ActionResult
from shared.infrastructure.database.session_manager import dispose_engine
from shared.logger import getLogger

from .display import _display_action_result
from .exit_codes import EXIT_CONFIG_ERROR
from .prompts import confirm_action


logger = getLogger(__name__)
console = Console()
P = ParamSpec("P")
R = TypeVar("R")


@dataclass
# ID: 858a8748-1c63-461d-9101-dd6e742d6315
class CommandMetadata:
    dangerous: bool
    confirmation: bool
    requires_context: bool


COMMAND_REGISTRY: dict[str, CommandMetadata] = {}


def _build_core_context() -> Any:
    """Build the CLI CoreContext on demand (same steps as admin_cli.main)."""
    from body.infrastructure.bootstrap import create_core_context
    from body.services.service_registry import service_registry

    return create_core_context(service_registry)


def _command_line() -> str:
    """``core-admin`` and the words typed before the first option."""
    words = ["core-admin"]
    for arg in sys.argv[1:]:
        if arg.startswith("-"):
            break
        words.append(arg)
    return " ".join(words) + " --write"


def _stdin_is_tty() -> bool:
    try:
        return sys.stdin.isatty()
    except (AttributeError, ValueError):  # replaced or closed stdin
        return False


# ID: fb0ffe71-cd19-4f82-b36e-11bb9b424821
def core_command(
    *,
    dangerous: bool = False,
    confirmation: bool = False,
    requires_context: bool = True,
    offline_capable: bool = False,
    requires_brain_services: bool | None = None,
):
    """
    Primary constitutional wrapper for CORE CLI commands.

    `offline_capable=True` declares that the command can run without a DB
    or Qdrant connection when invoked with `--offline`. When the runtime
    flag is set and this declaration is in place, the wrapper skips the
    eager fetch of `qdrant_service` / `cognitive_service` /
    `auditor_context` — those services connect to PostgreSQL/Qdrant on
    construction and would crash for a pip-installed runtime that has no
    DB available. See #544.

    `requires_brain_services` follows `requires_context` when not given: a
    command that needs no context cannot read services from it, so none are
    warmed. Commands that only call CORE's API run for an account without
    `QDRANT_URL` or `DATABASE_URL`.

    `requires_brain_services=False` declares that a command is *inherently*
    stateless — it never reads `qdrant_service` / `cognitive_service` /
    `auditor_context` (e.g. file-only projections like `intent sync
    vocabulary` or `check`-style verifiers). Unlike `offline_capable`, which
    is gated on a runtime `--offline` flag, this unconditionally skips the
    eager warm-up: warming Qdrant raises when `QDRANT_URL` is unset, and
    warming the cognitive service opens a DB session that hangs when the DB
    is unreachable — neither of which such a command should ever incur. This
    lets these commands run in a stateless CI runner with no DB/Qdrant.
    """

    warm_brain_services = (
        requires_context if requires_brain_services is None else requires_brain_services
    )

    # ID: e5c51712-e73d-44d2-97a9-82b48817646d
    def decorator(func: Callable[P, R]) -> Callable[P, R]:
        COMMAND_REGISTRY[func.__name__] = CommandMetadata(
            dangerous, confirmation, requires_context
        )
        # Banner text recommends `--write`; only meaningful if the command
        # actually has a `write` parameter to toggle. Computed once per
        # decoration so the hot path doesn't re-introspect. See #504.
        has_write_param = "write" in inspect.signature(func).parameters
        # #912: name --yes in the closed-stdin hint only if the command has it.
        has_yes_param = "yes" in inspect.signature(func).parameters

        @functools.wraps(func)
        # ID: 77ebffad-b3e8-4cc7-8835-f49770a2a653
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            # A command gets its context only through its own `ctx` parameter.
            # A command without one has ctx None: requires_context=True stops
            # below, and no brain services are warmed for it.
            ctx = next(
                (a for a in args if isinstance(a, typer.Context)), kwargs.get("ctx")
            )
            if requires_context and (not ctx):
                console.print(
                    "[bold red]System Error: CLI command must accept 'ctx: typer.Context'[/bold red]"
                )
                raise typer.Exit(1)
            if requires_context and isinstance(ctx, typer.Context) and ctx.obj is None:
                # admin_cli.main skips the context build when "--help" is on
                # the command line; if that "--help" was really an option
                # value, the command still runs, so build the context here.
                ctx.obj = _build_core_context()
            write = bool(cast(dict[str, Any], kwargs).get("write", False))
            check = bool(cast(dict[str, Any], kwargs).get("check", False))
            if dangerous and has_write_param and (not write) and (not check):
                console.print(
                    "[bold yellow]⚠️  DRY RUN MODE[/bold yellow]\n   No changes will be made. Use [cyan]--write[/cyan] to apply.\n"
                )
            if dangerous and confirmation and write:
                yes = bool(cast(dict[str, Any], kwargs).get("yes", False))
                if not yes and not _stdin_is_tty():
                    # P1: an open stdin that is not a terminal (CI, scripts,
                    # agents) would wait at the prompt forever: stop at once.
                    console.print(
                        f"{_command_line()} needs confirmation and there is no "
                        "terminal: rerun with --yes.",
                        soft_wrap=True,
                    )
                    raise typer.Exit(EXIT_CONFIG_ERROR)
                if not yes:
                    if not confirm_action(
                        "[bold red]🚨 CONFIRM DANGEROUS OPERATION[/bold red]\n   Continue?",
                        abort_message="Cancelled.",
                        non_interactive_hint=(
                            "Re-run with --yes to confirm non-interactively."
                            if has_yes_param
                            else "Run it from an interactive terminal, or pipe the "
                            "answer (e.g. `echo y | core-admin ...`)."
                        ),
                    ):
                        raise typer.Exit(0)
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None
            if loop and loop.is_running():
                if asyncio.iscoroutinefunction(func):
                    return cast(Any, func)(*args, **kwargs)
                return cast(Any, func)(*args, **kwargs)

            # When the command declares `offline_capable=True` AND the
            # runtime invocation passes `--offline`, skip the eager
            # service fetch — the offline path uses the stateless
            # audit runner directly and never reaches DB or Qdrant.
            offline_run = bool(
                offline_capable and cast(dict[str, Any], kwargs).get("offline", False)
            )

            async def _run_with_teardown():
                try:
                    if (
                        not offline_run
                        and warm_brain_services
                        and ctx
                        and ctx.obj
                        and hasattr(ctx.obj, "registry")
                    ):
                        core_context = ctx.obj
                        if getattr(core_context, "qdrant_service", None) is None:
                            core_context.qdrant_service = (
                                await core_context.registry.get_qdrant_service()
                            )
                        if getattr(core_context, "cognitive_service", None) is None:
                            core_context.cognitive_service = (
                                await core_context.registry.get_cognitive_service()
                            )
                        if getattr(core_context, "auditor_context", None) is None:
                            core_context.auditor_context = (
                                await core_context.registry.get_auditor_context()
                            )
                    res = (
                        await cast(Any, func)(*args, **kwargs)
                        if asyncio.iscoroutinefunction(func)
                        else cast(Any, func)(*args, **kwargs)
                    )
                    if isinstance(res, ActionResult):
                        _display_action_result(res)
                        if not res.ok:
                            raise typer.Exit(1)
                    elif res is not None:
                        logger.info(res)
                    return res
                finally:
                    if ctx and ctx.obj:
                        for attr in [
                            "qdrant_service",
                            "cognitive_service",
                            "auditor_context",
                        ]:
                            if hasattr(ctx.obj, attr):
                                setattr(ctx.obj, attr, None)
                        if hasattr(ctx.obj, "registry"):
                            registry = ctx.obj.registry
                            if hasattr(registry, "_instances"):
                                registry._instances.clear()
                    await asyncio.sleep(0)
                    await dispose_engine()

            try:
                return cast(R, asyncio.run(_run_with_teardown()))
            except typer.Exit:
                raise
            except Exception as e:
                from rich.markup import escape as _escape

                console.print(
                    f"\n[bold red]❌ Command failed:[/bold red]\n   {_escape(f'{type(e).__name__}: {e}')}"
                )
                logger.error(traceback.format_exc())
                raise typer.Exit(1)

        return wrapper

    return decorator


# ID: 530827c4-1788-449c-aaca-4e44d0e6fd5d
def async_command(func: Callable[..., Any]) -> Callable[..., Any]:
    """
    Simpler async wrapper for non-core commands that still need loop management.

    A command runs to completion in its own event loop. Called inside a
    running loop it raises instead of returning a coroutine nobody awaits,
    which would end the command silently without running it (#1395 W9).
    """

    @functools.wraps(func)
    # ID: fad2065e-ee80-4b3f-8e82-75f3e2ffa768
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        if loop and loop.is_running():
            raise RuntimeError(
                f"{func.__name__} is a CLI command and cannot run inside an "
                "already-running event loop; await the function it calls instead."
            )
        return asyncio.run(func(*args, **kwargs))

    return wrapper
