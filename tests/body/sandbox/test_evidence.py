# tests/body/sandbox/test_evidence.py
"""When does a check that ran under the owner's account count? (#1609)

Only on a host whose root-owned principals file says ``mode: solo``. These
tests write real files and read them with the real loader.
"""

from __future__ import annotations

import os
import pwd
from pathlib import Path

import pytest

from body.sandbox import evidence
from shared.infrastructure.principal_binding import load_principal_binding


ME = pwd.getpwuid(os.getuid()).pw_name


def _host(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, text: str | None, **kw: int
) -> None:
    path = tmp_path / "principals.yaml"
    if text is not None:
        path.write_text(text, encoding="utf-8")
        path.chmod(0o644)
    tmp_path.chmod(0o755)
    owner = {"trusted_owner_uid": os.getuid(), **kw}
    monkeypatch.setattr(
        evidence,
        "load_principal_binding",
        lambda: load_principal_binding(path, **owner),
    )


_SOLO = f"mode: solo\nprincipals:\n  {ME}: principal.governor\n"
_SEPARATED = f"principals:\n  {ME}: principal.producer\n"


def test_solo_mode_accepts_local_and_says_so(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _host(monkeypatch, tmp_path, _SOLO)
    assert evidence.is_evidence("local") and evidence.is_evidence("service")
    assert "owner's account" in (evidence.evidence_note("local") or "")
    assert evidence.evidence_note("service", None) is None


@pytest.mark.parametrize(
    ("text", "kw"),
    [
        (_SEPARATED, {}),
        (None, {}),
        ("mode: solo\n", {}),
        (_SOLO, {"trusted_owner_uid": os.getuid() + 1}),
        (_SOLO, {"service_uid": os.getuid() + 1}),
    ],
    ids=["separated", "no-file", "broken", "not-root-owned", "another-account"],
)
def test_every_other_host_needs_the_service(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, text: str | None, kw: dict
) -> None:
    # The environment has no say.
    monkeypatch.setenv("CORE_SANDBOX_MODE", "local")
    _host(monkeypatch, tmp_path, text, **kw)
    assert not evidence.is_evidence("local")
    assert "isolation 'local'" in (evidence.evidence_problem("local") or "")
    assert evidence.evidence_note("local") is None
    assert evidence.is_evidence("service")


@pytest.mark.parametrize("isolation", [None, "", "none", "LOCAL"])
def test_an_unknown_isolation_never_counts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, isolation: str | None
) -> None:
    _host(monkeypatch, tmp_path, _SOLO)
    assert not evidence.is_evidence(isolation)
