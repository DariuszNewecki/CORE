# src/will/autonomy/order_advice.py
"""Advice before an order is planned: facts from CORE, an opinion from an AI,
and the governor's go or no.

CORE looks up who uses the files an order names (no AI). One AI call then
answers six questions about the order. Both are recorded and shown, and the
governor decides. The advice never starts or stops an order, and the planner
never sees it: a failed advice is no go and no no.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx

from body.services.order_evidence import Evidence, gather_evidence
from body.services.order_facts import RepoTexts, names_in_order, order_facts
from shared.ai.prompt_model import OutputContractError, PromptModel
from shared.infrastructure.llm.spend_meter import Spend
from shared.logger import getLogger
from shared.protocols.blackboard_poster import ReportPoster
from shared.utils.import_graph import ImportGraph


logger = getLogger(__name__)

GO = "go"
NO = "no"

_HEADINGS = (
    "WHY",
    "TRUE",
    "HAVE IT OR CLASH",
    "USE AND IMPACT",
    "OTHER WAY",
    "SOLVED",
    "OUTCOME",
)
_HEADING = re.compile(
    rf"^[ \t#*_\d.)]*({'|'.join(_HEADINGS)})[*_]*[ \t]*(?:[:.\-\u2013\u2014][ \t*_]*|$)",
    re.M,
)
_OUTCOME = re.compile(
    r"[\s*_`\"']*(go|ask|advise[_ ]against)(?:[*_`\"']+|(?=\s*(?:$|[:.;\u2013\u2014\n]|- )))",
)
# The screen writes this label itself.
_PROBLEM_LABEL = re.compile(r"^(?:the )?problem\s*[:\u2013\u2014]\s*", re.I)
_ANOTHER = re.compile(r"\s*(?:/|\||or\b)")


@dataclass(frozen=True)
# ID: 86af5e59-3cd9-4c37-8f94-ff1c3e17d874
class AdviceSummary:
    """The parts of an answer the governor reads first."""

    outcome: str
    problem: str
    why: str
    question: str


@dataclass(frozen=True)
# ID: 53fd4756-58dd-4510-97d7-32188c0210ae
class OrderAdvice:
    """What the governor sees before deciding on an order."""

    order: str
    facts: list[str]
    """Looked up by CORE. Nothing an AI wrote is in here."""
    answer: str | None = None
    """The AI's full answer, or None: then `failure` says why."""
    failure: str = ""
    model: str = ""
    usd: Decimal = Decimal(0)
    left_out: list[str] = field(default_factory=list)
    unread: list[str] = field(default_factory=list)

    # ID: 7ab2ff4c-39ab-4575-810d-022f4d516953
    def summary(self) -> AdviceSummary | None:
        """The answer in parts, or None when it can't be read that way."""
        return read_answer(self.answer) if self.answer else None

    # ID: 8867c6c2-d79d-40d7-8003-9464144397b1
    def as_payload(self) -> dict[str, Any]:
        """For the record."""
        summary = self.summary()
        return {
            "facts": self.facts,
            "answer": self.answer,
            "outcome": summary.outcome if summary else None,
            "no_advice": self.failure or None,
            "model": self.model or None,
            "usd": float(self.usd),
            "left_out": self.left_out,
            "could_not_read": self.unread,
        }


AskGovernor = Callable[[OrderAdvice], Awaitable[str | None]]
"""Shows the advice and returns ``go``, ``no``, or None when no answer came."""


@dataclass(frozen=True)
# ID: 29bb974a-a825-4e43-9fca-28a5050d7744
class NotStarted:
    """Why the governor's step ended an order."""

    reason: str
    detail: str


# ID: 4bc4dbee-8861-4f18-bd93-cc2a53e6c99b
async def governor_decides(
    poster: ReportPoster,
    run_id: str,
    context: Any,
    order: str,
    ask: AskGovernor | None,
    spend: Spend,
) -> NotStarted | None:
    """Get the advice, record it, ask the governor, record the answer.

    Returns None when the order goes on. *ask* is None for a caller with nobody
    to ask: that is recorded, and the order goes on as it did before.
    """
    subject = f"goal_run.{run_id}"
    if ask is None:
        await poster.post_report(
            f"{subject}.advice",
            {"run_id": run_id, "no_advice": "no advice: nobody to ask"},
        )
        return None

    advice = await get_advice(context, order, spend)
    await poster.post_report(
        f"{subject}.advice", {"run_id": run_id, "order": order, **advice.as_payload()}
    )
    failure = ""
    try:
        answer = await ask(advice)
    except Exception as exc:
        logger.warning("The governor could not be asked", exc_info=True)
        answer, failure = None, f"{type(exc).__name__}: {exc}"
    if answer not in (GO, NO):
        answer = None
    await poster.post_report(
        f"{subject}.governor_answer",
        {
            "run_id": run_id,
            "answer": answer or "no answer",
            "detail": failure,
            "answered_at": datetime.now(UTC).isoformat(),
        },
    )
    if answer == GO:
        return None
    if answer == NO:
        return NotStarted("declined_by_governor", "the governor said no")
    return NotStarted(
        "no_answer_from_governor", f"no answer was given{failure and f' ({failure})'}"
    )


# ID: 10bb60d1-41c7-4650-b53e-c2cfaa464d85
async def get_advice(context: Any, order: str, spend: Spend) -> OrderAdvice:
    """Look up the facts and ask the AI once. Never raises: what failed is
    said in the result."""
    repo_path = Path(context.git_service.repo_path)
    try:
        # Reading some thousand files must not hold up the worker's lease.
        facts, evidence = await asyncio.to_thread(_look_up, repo_path, order)
    except Exception as exc:
        logger.warning("order advice: the look-up failed", exc_info=True)
        why = f"{type(exc).__name__}: {exc}"
        return OrderAdvice(
            order=order,
            facts=[f"could not check: {why}"],
            failure="the evidence could not be collected",
        )

    unpriced, usd = spend.unpriced, spend.usd
    answer, model, failure = await _ask_ai(context, order, facts, evidence)
    if answer is not None and spend.unpriced > unpriced:
        answer, failure = None, f"the price of {model} is not known"
    return OrderAdvice(
        order=order,
        facts=facts,
        answer=answer,
        failure=failure,
        model=model,
        usd=spend.usd - usd,
        left_out=evidence.left_out,
        unread=evidence.unread,
    )


def _look_up(repo_path: Path, order: str) -> tuple[list[str], Evidence]:
    repo, graph = RepoTexts(repo_path), ImportGraph(repo_path)
    names = names_in_order(order, repo, graph)
    facts = order_facts(names, repo, graph)
    evidence = gather_evidence(order, names, repo, graph)
    facts += [f"could not read for the advice: {what}" for what in evidence.unread]
    return facts, evidence


async def _ask_ai(
    context: Any, order: str, facts: list[str], evidence: Evidence
) -> tuple[str | None, str, str]:
    """The answer, the model that gave it, and why there is no answer."""
    try:
        prompt = PromptModel.load("order_advice")
        client = await context.cognitive_service.aget_client_for_role(
            prompt.manifest.role, high_reasoning=True
        )
    except Exception as exc:
        return None, "", f"no model: {_short(exc)}"
    try:
        answer = await prompt.invoke(
            {"order": order, "facts": "\n".join(facts), "evidence": evidence.text},
            client=client,
            user_id="order_advice",
        )
    except (httpx.TimeoutException, TimeoutError):
        return None, "", "the AI did not answer in time"
    except OutputContractError:
        return None, "", "the AI gave no answer"
    except Exception as exc:
        logger.warning("order advice: the AI call failed", exc_info=True)
        return None, "", f"the AI call failed: {_short(exc)}"
    # The client can fall back to another model than the first choice.
    model = getattr(client, "served_model", None) or getattr(client, "model_name", "")
    return answer, str(model or "unknown model"), ""


# ID: 2a8629e6-8f08-4f6a-97b4-79694d47cfa0
def read_answer(answer: str) -> AdviceSummary | None:
    """Take the short version from the answer's own headings. None when the
    headings or one clear outcome are missing."""
    marks = list(_HEADING.finditer(answer))
    if tuple(mark[1] for mark in marks) != _HEADINGS:
        return None
    ends = [mark.start() for mark in marks[1:]] + [len(answer)]
    parts = {
        mark[1]: answer[mark.end() : end].strip()
        for mark, end in zip(marks, ends, strict=True)
    }
    outcome = _OUTCOME.match(parts["OUTCOME"])
    if outcome is None:
        return None
    rest = parts["OUTCOME"][outcome.end() :]
    if _ANOTHER.match(rest):
        return None
    rest = _plain(rest).lstrip(" :.;,-\u2013\u2014")
    kind = outcome[1].replace("_", " ")
    asks = kind == "ask"
    # A go needs no reason of its own: the answer's other parts carry it.
    no_reason = "no separate reason given" if kind == GO else "not stated"
    return AdviceSummary(
        outcome=kind,
        problem=_PROBLEM_LABEL.sub("", _plain(parts["WHY"])) or "not stated",
        why="see the question" if asks else rest or no_reason,
        question=(rest or "not stated") if asks else "none",
    )


def _plain(text: str) -> str:
    """One line, without the marks of Markdown."""
    return " ".join(re.sub(r"[*`#]+|^\s*- ", " ", text, flags=re.M).split())


def _short(exc: Exception) -> str:
    return f"{type(exc).__name__}: {exc}"[:300]
