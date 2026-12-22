# src/mind/coherence/second_look.py
"""The second look: open the full texts behind each CCC suspicion and settle it.

ADR-067, governor decision 2026-12-22 (#1571): the first pass compares short
excerpts and suspects; of the 20 suspicions of run 14af4a8e, 14 were false and
reading the full texts showed it. This step reads them, before the governor
does, and gives each suspicion one of three verdicts:

- ``false_alarm``: it looks false, with the reason.
- ``real``: with the sentences that prove it and a suggested fix.
- ``unsure``: left to the governor.

The judge is an LLM, so its evidence is checked without one: every sentence it
quotes must stand in the text it was given. A verdict whose evidence does not
hold, a text that could not be read whole, or a failed call is ``unsure``,
never ``false_alarm``: a real problem is not dropped on a guess. For the same
reason a false alarm needs two readings: the second one is told what the first
concluded and looks for what it missed. If they disagree, the governor decides.

It is advice and nothing more: it dismisses no suspicion and changes no
document. Tried on 53 suspicions the governor had answered, it called 5 of the
17 real ones a false alarm (2026-12-22), so the governor still decides on each.
"""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from shared.ai.response_parser import extract_json_safe
from shared.infrastructure.intent.law_roots import law_path
from shared.logger import getLogger

from .checks.base import CoherenceCandidate


logger = getLogger(__name__)

FALSE_ALARM = "false_alarm"
REAL = "real"
UNSURE = "unsure"

# These checks compare exact names and paths; there is nothing to interpret.
_EXACT_CHECKS = frozenset(
    {"DISPATCH_PARITY", "PATH_REF", "INTENT_BINDING", "CROSS_NS_DIRECTION"}
)
# The checks the judge was tried on; every other suspicion goes to the governor.
_JUDGED_CHECKS = frozenset({"SAMECONCERN", "R1_SCOPED", "ROW3_CITATION"})
# A contradiction needs both of its sides quoted.
_TWO_SIDED = frozenset({"SAMECONCERN", "R1_SCOPED"})

_PROMPT = "coherence_second_look"
_USER_ID = "coherence_checker"
_CALL_TIMEOUT = 180
_MAX_DOCUMENT_CHARS = 300_000
_MIN_QUOTE_CHARS = 15

# Written in capitals these words state a requirement (RFC 2119); in lower case
# they may be ordinary prose.
_REQUIREMENT = re.compile(r"\b(MUST|SHALL|REQUIRED|MAY NOT)\b")

_FIRST_READING = "This is the first reading."
_SECOND_READING = (
    "This is the second reading. A first reader called the suspicion a false "
    "alarm, for this reason: {reason}\n"
    "Assume that reader missed something and look for it: a sentence elsewhere in "
    "the texts, a point in time, a case the reason does not cover. If you find it, "
    "answer real or unsure. Answer false_alarm only if the reason holds in full."
)


@dataclass(frozen=True)
# ID: 38941a36-7d95-4aaf-a353-53a7bd025623
class Look:
    """What the second look found out about one suspicion."""

    verdict: str
    reason: str
    quotes: list[str] = field(default_factory=list)
    suggested_fix: str = ""
    needs_decision: bool = False

    # ID: 6baac5bf-c78f-4e73-8afd-054b3491e38b
    def as_record(self, candidate_id: str) -> dict[str, Any]:
        """The entry stored in the run's manifest."""
        return {
            "candidate_id": candidate_id,
            "verdict": self.verdict,
            "reason": self.reason,
            "quotes": self.quotes,
            "suggested_fix": self.suggested_fix,
            "needs_decision": self.needs_decision,
        }


@dataclass(frozen=True)
class _Texts:
    """The texts behind a suspicion."""

    shown: str
    """What the judge reads: the texts, each with the passage meant in it."""
    evidence: str
    """What a quote must stand in: the files' own text only. The passage may
    come from an older index, so it proves nothing."""
    complete: bool


# ID: 52991487-3b8d-4f9e-b488-ef15dc18e021
async def take_second_look(
    cognitive_service: Any, repo_root: Path, candidate: CoherenceCandidate
) -> Look:
    """Settle one suspicion against the full texts it is about."""
    if candidate.relation in _EXACT_CHECKS:
        return Look(REAL, "Found by an exact check; nothing to interpret.")
    if candidate.relation not in _JUDGED_CHECKS:
        return Look(UNSURE, "The second look does not cover this check.")
    try:
        texts = _gather(repo_root, candidate)
    except (OSError, ValueError) as exc:
        return Look(UNSURE, f"Its texts could not be read: {exc}")
    try:
        first = _settle(
            candidate,
            texts,
            await _ask(cognitive_service, candidate, texts, _FIRST_READING),
        )
        if first.verdict != FALSE_ALARM:
            return first
        reading = _SECOND_READING.format(reason=first.reason)
        second = _settle(
            candidate,
            texts,
            await _ask(cognitive_service, candidate, texts, reading),
        )
    except Exception as exc:
        logger.warning("Second look: call failed: %s", exc)
        return Look(UNSURE, f"The second look could not run: {str(exc)[:200]}")
    if second.verdict == FALSE_ALARM:
        return first
    return Look(
        UNSURE,
        f"Two readings disagree. False alarm, because: {first.reason} "
        f"Against that: {second.reason}",
        first.quotes + second.quotes,
    )


async def _ask(
    cognitive_service: Any,
    candidate: CoherenceCandidate,
    texts: _Texts,
    reading: str,
) -> object:
    from shared.ai.prompt_model import PromptModel

    model = PromptModel.load(_PROMPT)
    client = await cognitive_service.aget_client_for_role(model.manifest.role)
    raw = await asyncio.wait_for(
        model.invoke(
            context={
                "check": candidate.relation,
                "claim": candidate.claim,
                "rationale": candidate.rationale,
                "documents_text": texts.shown,
                "reading": reading,
            },
            client=client,
            user_id=_USER_ID,
        ),
        timeout=_CALL_TIMEOUT,
    )
    return extract_json_safe(raw)


def _settle(candidate: CoherenceCandidate, texts: _Texts, answer: object) -> Look:
    """The verdict the evidence supports; ``unsure`` when it does not hold."""
    if isinstance(answer, list) and len(answer) == 1:
        answer = answer[0]
    if not isinstance(answer, dict):
        return Look(UNSURE, "The second look gave no readable answer.")
    verdict = answer.get("verdict")
    reason = str(answer.get("reason") or "").strip()
    raw_quotes = answer.get("quotes")
    quotes = [
        q.strip()
        for q in (raw_quotes if isinstance(raw_quotes, list) else [])
        if isinstance(q, str) and q.strip()
    ]
    if verdict not in (FALSE_ALARM, REAL) or not reason:
        return Look(UNSURE, reason or "The second look could not settle it.", quotes)

    haystack = _plain(texts.evidence)
    lines = {_plain(line) for line in texts.evidence.splitlines()}
    missing = [q for q in quotes if not _stands_in(q, haystack, lines)]
    if missing:
        return Look(
            UNSURE,
            f"It answered {verdict}, but this quote is not in the texts: "
            f"{missing[0][:200]!r}. Its reason was: {reason}",
        )
    needed = 2 if verdict == REAL and candidate.relation in _TWO_SIDED else 1
    if _distinct(quotes) < needed:
        return Look(
            UNSURE,
            f"It answered {verdict} without quoting enough of the texts. "
            f"Its reason was: {reason}",
            quotes,
        )
    if verdict == FALSE_ALARM:
        if not texts.complete:
            return Look(
                UNSURE,
                "It answered false_alarm, but a text was too long to show whole. "
                f"Its reason was: {reason}",
                quotes,
            )
        if candidate.relation == "ROW3_CITATION" and any(
            _REQUIREMENT.search(passage) for passage in candidate.excerpts
        ):
            return Look(
                UNSURE,
                "It answered false_alarm, but the section says MUST, SHALL or "
                f"REQUIRED. Its reason was: {reason}",
                quotes,
            )
        return Look(FALSE_ALARM, reason, quotes)
    return Look(
        REAL,
        reason,
        quotes,
        suggested_fix=str(answer.get("suggested_fix") or "").strip(),
        needs_decision=answer.get("needs_decision") is True,
    )


def _plain(text: str) -> str:
    """Text without what a faithful quote may differ in: line breaks, escapes,
    markdown emphasis, quote style and case."""
    text = text.replace("\\n", " ").replace("\\", "")
    text = re.sub(r"[*`]", "", text)
    text = re.sub('[\u2018\u2019\u201c\u201d"]', "'", text)
    return " ".join(text.split()).casefold()


def _stands_in(quote: str, haystack: str, lines: set[str]) -> bool:
    """In the texts; a short quote only as a whole line, such as a field."""
    plain = _plain(quote)
    return plain in lines or (len(plain) >= _MIN_QUOTE_CHARS and plain in haystack)


def _distinct(quotes: list[str]) -> int:
    """How many quotes are different passages, not parts of one another."""
    kept: list[str] = []
    for quote in sorted({_plain(q) for q in quotes}, key=len, reverse=True):
        if not any(quote in longer for longer in kept):
            kept.append(quote)
    return len(kept)


def _gather(repo_root: Path, candidate: CoherenceCandidate) -> _Texts:
    """Every document of the suspicion, whole. For an ADR that is the whole
    decision record: the decision that settles two older ones is often a third,
    which neither of them names."""
    parts: dict[str, str] = {}
    passages: list[str] = []
    complete = True
    for index, document in enumerate(candidate.documents):
        path = law_path(repo_root, document)
        if not path.is_file():
            raise ValueError(f"{document} is not a file")
        excerpt = candidate.excerpts[index] if index < len(candidate.excerpts) else ""
        if excerpt:
            passages.append(f"=== passage meant in {document} ===\n{excerpt}")
        content = _readable(path)
        if len(content) > _MAX_DOCUMENT_CHARS:
            complete = False
            at = max(0, content.find(excerpt) - _MAX_DOCUMENT_CHARS // 2)
            content = content[at : at + _MAX_DOCUMENT_CHARS]
        parts.setdefault(content, f"=== {document} ===\n{content}")
    return _Texts(
        shown="\n\n".join([*parts.values(), *passages]),
        evidence="\n\n".join(parts),
        complete=complete,
    )


def _readable(path: Path) -> str:
    content = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix == ".json":
        # Without \\uXXXX escapes, so that a quoted sentence can be found again.
        return json.dumps(json.loads(content), indent=1, ensure_ascii=False)
    return content
