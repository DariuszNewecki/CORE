# src/cli/utils/loosened_text.py

"""The words for an audit's ``loosened_rules`` (#1640), shared by its output
formats: which rules a change loosens, "none", or "not compared" and why."""

from __future__ import annotations

from typing import Any


NOTE = "This does not change the verdict."


def _flat(value: object) -> str:
    """One line: names and patterns come from the audited repository."""
    return " ".join(str(value).split())


# ID: 5c3d9a80-1f6e-47b2-a4c5-e8072b9d6f13
def headline(loosened: dict[str, Any]) -> str:
    """The one sentence that is always shown."""
    base = _flat(loosened.get("base"))
    commit = str(loosened.get("base_commit") or "")[:12]
    against = commit if commit and base.startswith(commit) else f"{base} ({commit})"
    if not loosened.get("compared"):
        return f"Loosened rules: not compared with {base}: " + _flat(
            loosened.get("reason")
        )
    count = len(loosened.get("rules") or [])
    if not count:
        return f"Loosened rules: none, compared with {against}."
    return f"Loosened rules: {count}, compared with {against}. {NOTE}"


# ID: e27f41b6-0a9c-4d35-b6f8-93c1d5e8a704
def entries(loosened: dict[str, Any]) -> list[tuple[str, str]]:
    """(what was loosened, the file that did it), one per loosened rule."""
    return [
        (_flat(rule.get("message")), _flat(rule.get("path")))
        for rule in loosened.get("rules") or []
    ]


# ID: b80c6e57-3d14-4f9a-8e2b-6a75f0c3d918
def loosened_lines(result: dict[str, Any]) -> list[str]:
    """Plain text lines; empty when the audit was given no base."""
    loosened = result.get("loosened_rules")
    if not loosened:
        return []
    return [headline(loosened)] + [
        f"  - {message} ({path})" for message, path in entries(loosened)
    ]


# ID: 47d2f9c3-8b60-4e1d-9a37-c5f4e6018ba2
def loosened_markdown(result: dict[str, Any]) -> str:
    """The same list for GitHub's job summary; empty without a base."""
    loosened = result.get("loosened_rules")
    if not loosened:
        return ""

    def _code(text: str) -> str:
        return "`" + text.replace("`", "'") + "`"

    # The names come from the audited repository: shown as code, never rendered.
    lines = ["### Rules this change loosens", "", _code(headline(loosened))]
    found = entries(loosened)
    if found:
        lines += [""] + [f"- {_code(text)} in {_code(path)}" for text, path in found]
    return "\n".join(lines) + "\n"


__all__ = ["entries", "headline", "loosened_lines", "loosened_markdown"]
