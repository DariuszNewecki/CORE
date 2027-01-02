# src/shared/infrastructure/bundled_prompts.py

"""Bundled prompt corpus resolver (#909).

The published ``core-runtime`` wheel carries the prompt corpus as package
data under ``shared._prompts`` -- the wheel-side mirror of the repository's
prompt root (``PathResolver.prompts_dir``). This module is the only place
that names that package. Two rules, both decided by :func:`release_prompt`:

- **CORE's own prompts, in an installed release: the release's copy.** The
  prompt is then the same commit as the code that uses it. The repository
  CORE works on follows main, so its prompts are merged but perhaps not
  promoted yet; they are never used, not even when the release lacks one.
- **Everything else: repository first, bundle second.** A consumer looks at the repository's prompt root and falls
back here only when the repository does not carry the artifact, so an
adopter's own prompts always win and a missing artifact still surfaces as
the loader's ordinary ``FileNotFoundError`` rather than as unrelated content.

Resources are read through ``importlib.resources`` ``Traversable`` objects.
A Traversable is not promised to be a filesystem ``Path`` (an installed wheel
is, a zipimported one is not), so callers that only need to *read* use the
Traversable directly (``is_file`` / ``read_text``), and callers that
genuinely need files on disk take :func:`bundled_prompts_as_path`, whose
lifetime bounds any temporary extraction. The bundle is never a write
destination.

Pure functions; no ``get_intent_repository()`` and no settings import, so
this is usable before bootstrap.
"""

from __future__ import annotations

import importlib.resources
from collections.abc import Iterator
from contextlib import contextmanager
from importlib.resources.abc import Traversable
from pathlib import Path


_PROMPTS_PACKAGE = "shared._prompts"

# Where the bundled corpus has its source in CORE's own repository.
_OWN_PROMPTS_SUBDIR = ("src", "shared", "_prompts")

# Package-only files that are not prompt payload (parity and listings skip them).
_PACKAGE_MARKERS = frozenset({"__init__.py"})


# ID: d62f5e9f-8dc1-4781-a41a-55ad287e826a
def bundled_prompts_root() -> Traversable:
    """The bundled prompt corpus as a ``Traversable`` directory."""
    return importlib.resources.files(_PROMPTS_PACKAGE)


# ID: 69dea0d9-d009-4eda-8112-58f4f941d973
def bundled_prompt(name: str) -> Traversable | None:
    """The bundled artifact directory or loose prompt file called *name*.

    ``name`` is a single path component (``docstring_writer``,
    ``capability_definer.prompt``). Returns ``None`` when the bundle does not
    carry it, when *name* is a package marker, or when it is not a single
    component -- never a best-effort neighbour.
    """
    if not name or name in _PACKAGE_MARKERS or "/" in name or "\\" in name:
        return None
    if name in {".", ".."}:
        return None
    candidate = bundled_prompts_root().joinpath(name)
    if candidate.is_file() or candidate.is_dir():
        return candidate
    return None


# ID: b8235988-99b6-4868-bf95-2c270d9b2b97
def uses_release_prompts(prompts_root: Path) -> bool:
    """True when prompts asked for under *prompts_root* come from the release.

    That is so when this process runs an installed release (``core-deploy``
    wrote its identity) and *prompts_root* is the source of the bundled corpus.
    An adopter's own prompt folder is neither, and a source checkout or plain
    pip install has no release identity. An identity file that is there but
    damaged still marks a release: its prompts are still the ones its code needs.
    """
    from shared.infrastructure.code_identity import release_metadata_path

    return (
        prompts_root.parts[-len(_OWN_PROMPTS_SUBDIR) :] == _OWN_PROMPTS_SUBDIR
        and release_metadata_path().exists()
    )


# ID: d051936a-0828-41b8-b85b-bf538cef497f
def release_prompt(prompts_root: Path, name: str) -> Traversable | None:
    """The running release's prompt *name*, or None when the repository decides.

    The result may not exist: then the release has no such prompt, and the
    caller reports that instead of taking the repository's.
    """
    if not uses_release_prompts(prompts_root):
        return None
    return bundled_prompts_root().joinpath(name)


# ID: 5902eac8-de72-4517-9500-978da5f2448b
def prompt_artifact(prompts_root: Path, name: str) -> Traversable:
    """The PromptModel artifact directory in use for *name* (#909, #1720).

    The running release's for CORE's own prompts; otherwise the repository's,
    and the bundled copy only when the repository lacks *this* artifact. When
    none has it, the returned path does not exist and names where it was sought.
    """
    released = release_prompt(prompts_root, name)
    if released is not None:
        return released
    repo_dir = prompts_root / name
    if (repo_dir / "model.yaml").is_file():
        return repo_dir
    bundled = bundled_prompt(name)
    if bundled is not None and bundled.joinpath("model.yaml").is_file():
        return bundled
    return repo_dir


# ID: 60007f90-316a-4f2a-9748-e8a9d2d6630b
def is_package_marker(relative_path: str) -> bool:
    """True for files that exist only to make the mirror importable."""
    return Path(relative_path).name in _PACKAGE_MARKERS


@contextmanager
# ID: f69a575d-55e3-458e-b557-dd204befd7d6
def bundled_prompts_as_path() -> Iterator[Path]:
    """The bundled corpus materialised as a real directory, for the block.

    ``importlib.resources.as_file`` returns the package directory itself for
    an installed wheel and a temporary extraction otherwise; either way the
    path is valid only inside the ``with`` block. Read-only by contract.
    """
    with importlib.resources.as_file(bundled_prompts_root()) as path:
        yield path


__all__ = [
    "bundled_prompt",
    "bundled_prompts_as_path",
    "bundled_prompts_root",
    "is_package_marker",
    "prompt_artifact",
    "release_prompt",
    "uses_release_prompts",
]
