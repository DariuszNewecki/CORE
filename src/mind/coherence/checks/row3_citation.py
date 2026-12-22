# src/mind/coherence/checks/row3_citation.py
"""ROW3_CITATION — every normative paper § cites an enforcing rule or marks
itself aspirational.

Per ADR-073 D6 / topology §10.2 row 3. Operationalizes ADR-049 D2's existing
constitutional obligation that has been declared-but-unenforced.

Mechanism: split each paper into top-level §s, classify each via the §2.5
marker register from D10, emit when a normative section has no rule citation
and no aspirational/pending/deferred marker.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from shared.governance.coherence_harvester import (
    NOT_IN_FORCE_STATUSES,
    NormativeMarkerRegister,
    document_status,
)
from shared.infrastructure.git_service import GitService
from shared.infrastructure.intent.law_roots import law_glob, law_relpath, specs_root_for

from .base import CoherenceCandidate


_HEADING = re.compile(r"^(#{1,3})\s+(.+?)\s*$", re.MULTILINE)
_RULE_CITE = re.compile(r"\.intent/[\w\-.]+/[\w\-./*{}]+\.[a-z]+", re.IGNORECASE)
_LEADING_NUMBERING = re.compile(r"^[\d.]+\s*")

# Papers authored before this date are grandfathered: ADR-073 D6 operationalized
# the ROW3_CITATION invariant on 2026-05-26; pre-existing papers were never
# authored with this citation obligation in mind and are exempt from retroactive
# enforcement. Post-acceptance papers carry the full obligation.
_ROW3_OPERATIONALIZED = date(2026, 5, 26)

# Headings that legitimately use normative vocabulary about the paper's own
# process (amendment mechanism, status lifecycle) rather than about runtime
# behavior. ADR-049 D2's citation obligation does not apply — there is no
# operational rule to cite. Definition sections are deliberately NOT in this
# set; they carry rule-enforceable claims about the paper's subject.
# paper_status values (META/enums.json) whose MUSTs are not in-force doctrine:
# a draft proposes, a superseded or retired paper is history.
_NOT_DOCTRINE_STATUSES = NOT_IN_FORCE_STATUSES | frozenset({"draft"})

_BOILERPLATE_HEADINGS = frozenset(
    {
        "purpose",
        "abstract",
        "motivation",
        "problem statement",
        "the problem",
        "alignment statement",
        "conclusion",
        "closing statement",
        "summary",
        "non-goals",
        "relationship to other papers",
        "amendment discipline",
        "status: superseded",
        "why it was superseded",
        "constitutional identity",
        "constitutional identity (historical)",
    }
)


# ID: b70fb5d2-9de3-4575-b1b2-58f4c88cc147
class Row3CitationCheck:
    """Emit ROW3_CITATION for normative paper §s missing rule citation or aspirational marker."""

    relation = "ROW3_CITATION"

    # ID: 2cf281c7-a32b-4b91-ab6e-abe4ad406427
    def __init__(self, repo_root: Path, register: NormativeMarkerRegister) -> None:
        self._repo_root = Path(repo_root)
        self._register = register
        self._aspirational = re.compile(
            "|".join(re.escape(m) for m in register.aspirational_markers),
            re.IGNORECASE,
        )

    # ID: 8cbccb3a-6a50-4d88-82d6-e6b231434064
    async def run(self) -> list[CoherenceCandidate]:
        # F-42 ADR-091 D5 Phase 4: paper discovery routes through the
        # spec_markdown artifact-type universe filtered to .specs/papers/.
        from shared.infrastructure.intent.intent_repository import (
            get_intent_repository,
        )

        repo = get_intent_repository()
        spec_md_globs = repo.get_artifact_type("spec_markdown").content["discovery"]
        papers = specs_root_for(self._repo_root) / "papers"
        if not papers.is_dir():
            return []
        universe: set[Path] = set()
        for glob in spec_md_globs:
            universe.update(law_glob(self._repo_root, glob))
        paper_paths = sorted(p for p in universe if p.is_relative_to(papers))
        git = GitService(self._repo_root)
        candidates: list[CoherenceCandidate] = []
        for path in paper_paths:
            content = path.read_text(encoding="utf-8", errors="replace")
            # Only an in-force paper states doctrine: a draft's MUSTs are
            # proposals (aspirational by status), a superseded or retired
            # paper is history (paper_status, ADR-105 D5). Run 6558a043 flagged
            # 34 sections of draft papers.
            if document_status(content) in _NOT_DOCTRINE_STATUSES:
                continue
            rel = law_relpath(self._repo_root, path)
            first_seen = git.first_seen_date(rel)
            if first_seen is not None and first_seen < _ROW3_OPERATIONALIZED:
                continue
            for heading, section_text in _iter_sections(content):
                normalized = _LEADING_NUMBERING.sub("", heading).strip().lower()
                if normalized in _BOILERPLATE_HEADINGS:
                    continue
                if not self._register.marker_pattern.search(section_text):
                    continue
                if _RULE_CITE.search(section_text):
                    continue
                if self._register.aspirational_markers and self._aspirational.search(
                    section_text
                ):
                    continue
                candidates.append(
                    CoherenceCandidate(
                        relation=self.relation,
                        documents=[rel],
                        excerpts=(section_text.strip(),),
                        claim=(
                            f"Paper § '{heading}' contains normative markers but "
                            "cites no enforcing rule and carries no aspirational/pending marker."
                        ),
                        rationale=(
                            "ADR-049 D2 (operationalized by topology row 3) requires "
                            "every normative paper § to either name a `.intent/rules/...` "
                            "artifact that enforces the claim, or explicitly mark "
                            "itself aspirational/pending/deferred. Neither was detected in "
                            "this section. Either backfill the rule citation or add "
                            "an aspirational marker so the claim's status is honest."
                        ),
                    )
                )
        return candidates


def _iter_sections(content: str):
    """Yield (heading_text, section_body) for each top-level heading."""
    matches = list(_HEADING.finditer(content))
    if not matches:
        return
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
        yield m.group(2).strip(), content[start:end]
