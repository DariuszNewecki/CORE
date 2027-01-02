# src/shared/infrastructure/git_service.py

"""
GitService: thin, testable wrapper around git commands used by CORE.

Responsibilities
- Validate repo path and .git presence on init.
- Provide small, composable operations (status, add, commit, etc.).
- Raise RuntimeError with useful stderr/stdout on git failures.

Constitutional sanctuary: this module is the sole permitted user of
subprocess for git operations — both synchronous (_run_command) and
asynchronous (_run_async). All other layers must go through this service;
Will workers in particular must not spawn git subprocesses directly
(governance.dangerous_execution_primitives [r]).
"""

from __future__ import annotations

import asyncio
import base64
import os
import re
import shutil
import subprocess
import uuid
from datetime import date, datetime
from pathlib import Path

from shared.infrastructure.intent.operational_config import load_operational_config
from shared.logger import getLogger
from shared.path_resolver import PathResolver


logger = getLogger(__name__)

CORE_ROLE = "facade"  # ADR-095 D3

_CFG_GIT = load_operational_config().git


# ID: afdd1e4f-113e-4043-ab55-8d941f06f8a0
def autonomous_identity() -> tuple[str, str]:
    """(name, email) for commits CORE produces autonomously (#951).

    ADR-101 D1: a commit carries the identity of whoever produced its
    bytes. Proposal execution and autonomous workers are CORE, not the
    person whose global git identity the daemon's account happens to have.
    Read from operational_config ``git.autonomous_author_*``.
    """
    return (_CFG_GIT.autonomous_author_name, _CFG_GIT.autonomous_author_email)


# ID: d959cb2b-361c-4982-a602-9eaa0b7cad66
def producer_identity(producer: str) -> tuple[str, str]:
    """(name, email) naming a proposal's producer as a commit's author.

    ADR-168 Amendment 2026-10-10 A6: the producer — the model or agent that
    wrote the bytes — is the git author; CORE, which applied them, is the
    committer (``autonomous_identity``). The name is the producer as
    recorded on the proposal; the address uses the domain of CORE's own
    configured address (``.invalid``, RFC 2606: never receives mail).
    """
    domain = _CFG_GIT.autonomous_author_email.rpartition("@")[2] or "core.invalid"
    local = re.sub(r"[^a-z0-9.-]+", "-", producer.lower()).strip("-.") or "producer"
    return (producer, f"{local}@{domain}")


# ID: b483a756-582b-4b64-b96c-f5936639f7ae
class StagingContaminationError(RuntimeError):
    """Raised by commit_paths when the staging area contains paths outside
    the declared production set (ADR-129 D1). Distinct from RuntimeError so
    callers can route D1 failures to mark_failed without catching all git
    errors (ADR-129 D7)."""


# ADR-071 D2.2 Phase 1: hermetic action execution via git worktree.
# Sandbox worktrees live under var/tmp/ (via PathResolver.tmp_dir) with names
# beginning SANDBOX_PREFIX so the orphan sweep on daemon boot can identify
# and reclaim them without touching unrelated worktrees.
# /tmp is prohibited per CLAUDE.md; all temp writes use var/tmp/.
SANDBOX_PREFIX = "core-action-sandbox-"
# Every git command CORE runs disables repository-supplied hooks and the
# filesystem monitor: both run commands named in `.git/config`, which is not
# trusted input (ADR-132 D10.11 step 1, route R3).
SAFE_GIT_OPTIONS: tuple[str, ...] = (
    "-c",
    "core.hooksPath=/dev/null",
    "-c",
    "core.fsmonitor=false",
)

# A sandbox worktree is created locked, its lock reason naming the owning
# process; the boot sweep removes only sandboxes whose owner is gone.
_SANDBOX_LOCK_PREFIX = "core-sandbox pid="

# ADR-155 D3: filename of the run-identity marker written inside a disposable
# demo run directory. marker_checked_remove() refuses to delete a directory
# whose marker is missing or whose content does not match the caller's run_id.
DEMO_RUN_MARKER_FILENAME = ".core-demo-run"


# ID: 4c70a9c7-ee57-40d7-80af-470c19223c21
class GitService:
    """Provides basic git operations for agents and services."""

    def __init__(self, repo_path: str | Path):
        """
        Initializes the GitService and validates the repository path.
        """
        self.repo_path = Path(repo_path).resolve()
        logger.info("GitService initialized for path %s", self.repo_path)

    def _run_command(self, command: list[str], cwd: Path | None = None) -> str:
        """Runs a git command and returns stdout; raises RuntimeError on failure."""
        try:
            effective_cwd = cwd or self.repo_path
            logger.debug(
                "Running git command: {' '.join(command)} in %s", effective_cwd
            )
            result = subprocess.run(
                ["git", *SAFE_GIT_OPTIONS, *command],
                cwd=effective_cwd,
                capture_output=True,
                text=True,
                check=True,
            )
            return result.stdout.strip()
        except subprocess.CalledProcessError as e:
            msg = e.stderr or e.stdout or ""
            logger.error("Git command failed: %s", msg)
            raise RuntimeError(f"Git command failed: {msg}") from e

    # ID: 06b9d4c8-a43e-4430-9f34-08d45747674a
    def init(self, path: Path):
        """Initializes a new Git repository at the specified path."""
        self._run_command(["init"], cwd=path)

    # ID: 82fee000-943a-45e9-a5d6-9d4894f16682
    def configure_local_identity(self, email: str, name: str) -> None:
        """Set a repo-local git author identity (ADR-155 D5).

        A disposable clone's commits must not depend on the operator's
        global ``~/.gitconfig`` — a child process re-rooted per D5 receives
        an explicit environment with no ``HOME`` inheritance, so global
        config is unreachable there, and a fresh "cold-room" host (D12/E15)
        may have no global identity configured at all. Setting it locally,
        scoped to this one repo, makes every commit inside the clone —
        whether authored from the parent process or the re-rooted child —
        independent of the host's own git configuration.
        """
        self._run_command(["config", "user.email", email])
        self._run_command(["config", "user.name", name])
        self._run_command(["config", "commit.gpgsign", "false"])

    # ID: cc819226-e33c-4559-a2d6-88d5d9e0ddaa
    def get_current_commit(self) -> str:
        """Returns the hash of the current HEAD commit."""
        return self._run_command(["rev-parse", "HEAD"])

    # ID: d139c53d-af81-4ced-88d9-58fb673179e5
    def has_head(self) -> bool:
        """True when HEAD resolves to a commit. A freshly initialised repository
        has none yet; that is a state, not a failure, so nothing is logged."""
        try:
            subprocess.run(
                ["git", "rev-parse", "--verify", "--quiet", "HEAD^{commit}"],
                cwd=self.repo_path,
                capture_output=True,
                text=True,
                check=True,
            )
        except subprocess.CalledProcessError:
            return False
        return True

    # ID: e7a5c19d-2f48-4b6c-9d3a-1f0b4e8c5d72
    def get_current_branch(self) -> str:
        """
        Returns the current branch name (e.g. 'main').

        Raises RuntimeError on failure — for example, when HEAD is detached
        or the repository has no commits yet. Callers that treat git
        metadata as optional should wrap this call.
        """
        return self._run_command(["rev-parse", "--abbrev-ref", "HEAD"])

    # ID: f8b6d2ae-3059-4c7d-ae4b-208c5f9d6e83
    def get_remote_url(self, remote: str = "origin") -> str:
        """
        Returns the configured URL for the given remote (default 'origin').

        Raises RuntimeError if the remote is not configured. Callers that
        treat the remote URL as optional should wrap this call.
        """
        return self._run_command(["remote", "get-url", remote])

    # ID: 62355f31-f9eb-4ac1-984e-eea556b29f31
    def get_staged_files(self) -> list[str]:
        """Returns a list of files that are currently staged for commit."""
        try:
            output = self._run_command(
                ["diff", "--cached", "--name-only", "--diff-filter=ACMR"]
            )
            if not output:
                return []
            return output.splitlines()
        except RuntimeError:
            return []

    # ID: ddc9fc71-b53c-4c91-bca1-8d36ebf1767c
    def write_tree(self) -> str:
        """Return the git object hash of the current index (``git write-tree``).

        Used by the isolated consequence-chain demo's before/after fingerprint
        (ADR-155 D2/D10) to detect any staged-but-uncommitted drift, distinct
        from ``get_current_commit()`` which only reflects committed HEAD.
        """
        return self._run_command(["write-tree"])

    # ID: f4de1b0d-a24e-4614-a0d4-52890bcc814b
    def list_tracked_files(self) -> list[str]:
        """Return every tracked file path (``git ls-files``).

        Used by the isolated consequence-chain demo's fingerprint (ADR-155
        D2/D10) to hash tracked working-tree content directly, catching
        unstaged modifications that ``write_tree()`` alone would miss.
        """
        output = self._run_command(["ls-files"])
        return output.splitlines() if output else []

    # ID: 7dbd1fed-8534-4bab-8323-5fd3ebe3caa7
    def list_untracked_files(self) -> list[str]:
        """Return untracked, non-ignored file paths (``git ls-files --others --exclude-standard``).

        Used by the isolated consequence-chain demo's fingerprint (ADR-155
        D2/D10 assertion 15) to prove pre-existing untracked bytes are
        unchanged after a run. Ignored paths (``.gitignore``) are excluded —
        the demo asserts nothing about runtime/build ephemera it never
        touched in the first place.
        """
        output = self._run_command(["ls-files", "--others", "--exclude-standard"])
        return output.splitlines() if output else []

    # ID: e506910f-2fc8-41ac-8f77-4dd79da1e6c6
    def is_git_repo(self) -> bool:
        """Returns True if a '.git' directory exists."""
        return (self.repo_path / ".git").exists()

    # ID: 1fdc163e-5305-462d-8fb2-7097172a1f40
    def is_committed(self, rel_path: str | Path) -> bool:
        """Return True if rel_path exists in the HEAD commit tree.

        Uses ``git ls-tree HEAD`` rather than ``ls-files`` so that staged-but-
        not-committed files return False — matching the set of files that would
        be present in a sandbox worktree created at HEAD (ADR-071 D2.2).
        """
        try:
            output = self._run_command(
                ["ls-tree", "--name-only", "HEAD", "--", str(rel_path)]
            )
            return bool(output.strip())
        except RuntimeError:
            return False

    # ID: a6624660-9944-40ae-8c02-265c51dfe73f
    def committed_bytes(self, rel_path: str, rev: str = "HEAD") -> bytes | None:
        """The exact bytes of ``rel_path`` at ``rev``; None when ``rev`` has no
        such file. Raises RuntimeError when git cannot answer (no repository,
        unknown revision, timeout, git missing)."""
        try:
            listed = subprocess.run(
                [
                    "git",
                    *SAFE_GIT_OPTIONS,
                    "ls-tree",
                    "--name-only",
                    rev,
                    "--",
                    rel_path,
                ],
                cwd=self.repo_path,
                capture_output=True,
                check=False,
                timeout=30,
            )
            if listed.returncode != 0:
                raise RuntimeError(
                    f"Git command failed: {listed.stderr.decode(errors='replace')}"
                )
            if not listed.stdout.strip():
                return None
            shown = subprocess.run(
                ["git", *SAFE_GIT_OPTIONS, "show", f"{rev}:{rel_path}"],
                cwd=self.repo_path,
                capture_output=True,
                check=False,
                timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise RuntimeError(f"Git command failed: {exc}") from exc
        if shown.returncode != 0:
            raise RuntimeError(
                f"Git command failed: {shown.stderr.decode(errors='replace')}"
            )
        return shown.stdout

    # ID: 6b1f0c52-93de-4a7b-8f14-2d5c7e90ab36
    def resolve_commit(self, ref: str) -> str | None:
        """The commit id *ref* names; None when this checkout does not hold it
        (no such branch, or a shallow checkout without that commit)."""
        try:
            return self._run_raw(
                [
                    "rev-parse",
                    "--verify",
                    "--quiet",
                    "--end-of-options",
                    f"{ref}^{{commit}}",
                ]
            ).strip()
        except RuntimeError:
            return None

    # ID: c6214c60-49de-4727-9eab-89e94df1d483
    def deleted_paths(self) -> set[str]:
        """Every path the history of HEAD deleted and HEAD does not have.

        A renamed file's old path counts as deleted. Raises RuntimeError when
        git cannot answer."""
        log = ["log", "--no-renames", "--diff-filter=D", "--format=", "--name-only"]
        ever = {p for p in self._run_raw([*log, "-z", "HEAD"]).split("\0") if p}
        return ever - set(self.ls_tree_blobs("HEAD", "."))

    # ID: 715fe14e-e905-4032-9721-35bc67639ed7
    def status_porcelain(self) -> str:
        """Return the porcelain status output with all untracked files listed
        individually (--untracked-files=all).

        The default git behaviour groups every file inside a brand-new directory
        under one ``?? dir/`` entry. That directory-level token never matches a
        file-level path in ``propagate_changes``'s ``only_paths`` allowlist,
        causing the intersection to be empty and nothing to propagate. Using
        ``--untracked-files=all`` forces file-level entries (e.g.
        ``?? tests/new_pkg/test_generated.py``) for all untracked content,
        including files in directories that are themselves new.
        """
        return self._run_command(["status", "--porcelain", "--untracked-files=all"])

    def _run_raw(self, command: list[str], stdin: str | None = None) -> str:
        """Run a git command and return stdout verbatim (no strip).

        For NUL-delimited (``-z``) output, where stripping would eat the
        leading status column of the first entry. Raises RuntimeError on
        failure, like ``_run_command``.
        """
        try:
            result = subprocess.run(
                ["git", *SAFE_GIT_OPTIONS, *command],
                cwd=self.repo_path,
                capture_output=True,
                text=True,
                input=stdin,
                check=True,
            )
            return result.stdout
        except subprocess.CalledProcessError as e:
            msg = e.stderr or e.stdout or ""
            raise RuntimeError(f"Git command failed: {msg}") from e

    @staticmethod
    # ID: 0266ed3c-ab7e-4c8a-a55b-e434cc1d3b3b
    def toplevel_of(path: str | Path) -> Path | None:
        """Return the work-tree root of the git repository containing path,
        or None when path is not inside a git work tree (ADR-169)."""
        try:
            result = subprocess.run(
                ["git", "rev-parse", "--show-toplevel"],
                cwd=Path(path),
                capture_output=True,
                text=True,
                check=True,
            )
        except (subprocess.CalledProcessError, OSError):
            return None
        top = result.stdout.strip()
        return Path(top) if top else None

    # ID: 38608e3e-6bcf-4bf3-815f-c3c3df261198
    def ls_tree_blobs(self, rev: str, pathspec: str) -> dict[str, str]:
        """Map repo-relative path -> blob id for every file under pathspec at rev."""
        out = self._run_raw(["ls-tree", "-r", "-z", rev, "--", pathspec])
        blobs: dict[str, str] = {}
        for entry in out.split("\0"):
            if not entry:
                continue
            meta, _, path = entry.partition("\t")
            parts = meta.split()
            if len(parts) == 3 and parts[1] == "blob":
                blobs[path] = parts[2]
        return blobs

    # ID: df1c585a-1f75-4f2c-a15f-0396000ffb16
    def hash_working_paths(self, pathspec: str) -> dict[str, str]:
        """Map repo-relative path -> blob id for the working-tree files under
        pathspec: tracked and untracked, honouring .gitignore. Computes ids
        with ``hash-object`` without writing objects; deleted tracked files
        are absent from the result."""
        listed = self._run_raw(
            ["ls-files", "-z", "-co", "--exclude-standard", "--", pathspec]
        )
        paths = sorted(
            {p for p in listed.split("\0") if p and (self.repo_path / p).is_file()}
        )
        if not paths:
            return {}
        ids = self._run_raw(
            ["hash-object", "--stdin-paths"], stdin="\n".join(paths) + "\n"
        ).split()
        return dict(zip(paths, ids, strict=True))

    # ID: 3fd72f33-7ee9-444f-ba14-a980878cca45
    def commits_between(self, base: str, head: str) -> list[tuple[str, str, list[str]]]:
        """Commits reachable from head but not from base, oldest first, as
        ``(sha, "Author Name <email>", [paths changed])`` (ADR-169 D4).

        The author is git metadata — asserted by whoever committed, not
        authenticated. Works when base is not an ancestor of head (rebase):
        the commits listed are exactly those new relative to base. Raises
        RuntimeError on failure (e.g. base no longer exists).
        """
        out = self._run_raw(
            [
                "-c",
                "core.quotepath=off",
                "log",
                "--reverse",
                "--format=%x00%H%x09%an <%ae>",
                "--name-only",
                f"{base}..{head}",
            ]
        )
        commits: list[tuple[str, str, list[str]]] = []
        for block in out.split("\0")[1:]:
            header, _, body = block.partition("\n")
            sha, _, author = header.partition("\t")
            paths = [line for line in body.splitlines() if line.strip()]
            commits.append((sha.strip(), author.strip(), paths))
        return commits

    # ID: 1c309e35-1982-4931-8de2-be044b34baf3
    def authors_since(self, ref: str, since: str) -> list[tuple[str, str]]:
        """Non-merge commits on *ref* since *since* (a date), as ``(author
        name, Co-Authored-By values joined by ';')``. Git metadata, asserted
        by whoever committed (the thesis sensor's authorship measure)."""
        out = self._run_raw(
            [
                "log",
                ref,
                "--no-merges",
                f"--since={since}",
                "--format=%an%x09%(trailers:key=Co-Authored-By,valueonly,separator=;)",
            ]
        )
        rows: list[tuple[str, str]] = []
        for line in out.splitlines():
            author, _, coauthors = line.partition("\t")
            rows.append((author, coauthors))
        return rows

    # ID: cc385744-2593-49a1-ba4c-833ca76a830d
    def fetch_branch(self, url: str, branch: str, into_ref: str) -> str:
        """Fetch ``branch`` from ``url`` into ``into_ref``; return its SHA.

        No ``+``: a non-fast-forward update of ``into_ref`` (an upstream
        rewrite) is refused by git and raises, never silently accepted.
        Only this side runs git: for an https URL nothing executes on the
        remote's behalf (ADR-132 D10 · D2).
        """
        self._run_raw(
            [
                "fetch",
                "--no-tags",
                "--no-recurse-submodules",
                url,
                f"refs/heads/{branch}:{into_ref}",
            ]
        )
        return self._run_command(["rev-parse", "--verify", f"{into_ref}^{{commit}}"])

    # ID: 4694fb21-65e4-4a46-8258-b5757b985579
    def resolve_ref(self, ref: str) -> str | None:
        """The commit ``ref`` names in this clone, or None when it does not exist."""
        result = subprocess.run(
            [
                "git",
                *SAFE_GIT_OPTIONS,
                "rev-parse",
                "--verify",
                "--quiet",
                f"{ref}^{{commit}}",
            ],
            cwd=self.repo_path,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            return None
        return result.stdout.strip() or None

    # ID: 9b0ba223-af83-4c59-990d-ca7e995e7bba
    def is_ancestor(self, ancestor: str, descendant: str) -> bool:
        """True when ``ancestor`` is reachable from ``descendant``.

        Exit 1 is the "no" answer; any other failure (unknown revision)
        raises instead of reading as "no".
        """
        result = subprocess.run(
            [
                "git",
                *SAFE_GIT_OPTIONS,
                "merge-base",
                "--is-ancestor",
                ancestor,
                descendant,
            ],
            cwd=self.repo_path,
            capture_output=True,
            text=True,
        )
        if result.returncode in (0, 1):
            return result.returncode == 0
        raise RuntimeError(f"Git command failed: {result.stderr or result.stdout}")

    # ID: 0775b188-eab5-4ef9-bf2b-679dd769f94b
    def arrivals(self, since: datetime) -> dict[str, datetime]:
        """The commits this checkout's HEAD holds now and did not hold at
        *since*, each with the moment HEAD moved to hold it.

        That moment comes from HEAD's reflog: a commit's own date says when it
        was made, which can be a day before this checkout moved on to it.
        Raises ValueError when there is no reflog to say it."""
        moves = [
            (sha, datetime.fromisoformat(selector[selector.index("{") + 1 : -1]))
            for sha, selector in (
                line.split(" ", 1)
                for line in self._run_command(
                    ["log", "-g", "--date=iso-strict", "--format=%H %gd", "HEAD"]
                ).splitlines()
            )
        ][::-1]
        if not moves:
            raise ValueError("HEAD has no reflog: no telling when a commit arrived")
        earlier = [move for move in moves if move[1] <= since]
        held = (earlier or moves)[-1 if earlier else 0][0]
        arrived: dict[str, datetime] = {}
        for sha, moved_at in moves[len(earlier) :]:
            for gone in self._run_command(["rev-list", f"{sha}..{held}"]).split():
                arrived.pop(gone, None)
            for new in self._run_command(["rev-list", f"{held}..{sha}"]).split():
                arrived[new] = moved_at
            held = sha
        return arrived

    # ID: ea1de1a7-3497-481e-a09e-4a95e771a931
    def added_paths(self, base: str, head: str) -> list[str]:
        """Paths added between two commits (repo-relative, unquoted)."""
        out = self._run_raw(
            ["diff", "--name-only", "-z", "--diff-filter=A", base, head]
        )
        return [p for p in out.split("\0") if p]

    # ID: cb0c71da-ecf3-4b3f-9c35-1058a1651e47
    def read_tree_update(self, from_sha: str, to_sha: str) -> None:
        """Move working files and the index from ``from_sha`` to ``to_sha``.

        ``read-tree -m -u`` refuses to overwrite local changes. HEAD does not
        move: call ``move_head`` after. The pair is not atomic, so callers
        journal around it (body.infrastructure.repo_sync).
        """
        self._run_command(["read-tree", "-m", "-u", from_sha, to_sha])

    # ID: ef327679-6a92-4142-872f-fbcf11d50cbb
    def move_head(self, to_sha: str, expected_from: str) -> None:
        """Move HEAD (through its branch) to ``to_sha``; refused if HEAD is
        no longer ``expected_from``."""
        self._run_command(
            [
                "update-ref",
                "-m",
                "core: fast-forward sync",
                "HEAD",
                to_sha,
                expected_from,
            ]
        )

    # -- Plumbing for a branch that is never checked out (test delivery) --

    def _run_env(self, command: list[str], env: dict[str, str]) -> str:
        """Like ``_run_command`` with extra environment variables."""
        try:
            result = subprocess.run(
                ["git", *SAFE_GIT_OPTIONS, *command],
                cwd=self.repo_path,
                capture_output=True,
                text=True,
                check=True,
                env={**os.environ, **env},
            )
            return result.stdout.strip()
        except subprocess.CalledProcessError as e:
            raise RuntimeError(f"Git command failed: {e.stderr or e.stdout}") from e

    # ID: 4f0d8a51-6b2e-4c39-9e7a-1d5b3c8f2a64
    def write_blobs(self, paths: list[str]) -> dict[str, str]:
        """Store the working-tree files ``paths`` as blobs; path -> blob id."""
        if not paths:
            return {}
        ids = self._run_raw(
            ["hash-object", "-w", "--stdin-paths"], stdin="\n".join(paths) + "\n"
        ).split()
        return dict(zip(paths, ids, strict=True))

    # ID: 2b7f5e93-8d1c-4a6e-9f30-c4e8a1b6d2f5
    def tree_with(self, base: str, changes: dict[str, str | None]) -> str:
        """The tree of ``base`` with ``changes`` applied (path -> blob id, or
        None to remove the path). Uses a throwaway index under var/tmp, so the
        repository's index and working tree are never touched."""
        tmp = PathResolver(self.repo_path).tmp_dir
        tmp.mkdir(parents=True, exist_ok=True)
        index = tmp / f"core-plumbing-index-{uuid.uuid4().hex}"
        env = {"GIT_INDEX_FILE": str(index)}
        try:
            self._run_env(["read-tree", base], env)
            for path, blob in sorted(changes.items()):
                if blob is None:
                    self._run_env(["update-index", "--force-remove", "--", path], env)
                else:
                    self._run_env(
                        [
                            "update-index",
                            "--add",
                            "--cacheinfo",
                            f"100644,{blob},{path}",
                        ],
                        env,
                    )
            return self._run_env(["write-tree"], env)
        finally:
            index.unlink(missing_ok=True)

    # ID: 7e4a1c86-5f2b-4d93-a8c0-3b9e6f1d4a72
    def commit_tree(
        self,
        tree: str,
        parents: list[str],
        message: str,
        *,
        identity: tuple[str, str],
        author: tuple[str, str] | None = None,
    ) -> str:
        """Create a commit object (no ref moves); return its SHA."""
        by = author or identity
        env = {
            "GIT_AUTHOR_NAME": by[0],
            "GIT_AUTHOR_EMAIL": by[1],
            "GIT_COMMITTER_NAME": identity[0],
            "GIT_COMMITTER_EMAIL": identity[1],
        }
        args = ["commit-tree", tree]
        for parent in parents:
            args += ["-p", parent]
        return self._run_env([*args, "-m", message], env)

    # ID: c5d9e2a7-1b4f-4e68-8a3d-9f6c0b2e7d14
    def update_ref(self, ref: str, new: str, expected_old: str | None) -> None:
        """Point ``ref`` at ``new``; refused unless it is at ``expected_old``
        (None: the ref must not exist yet)."""
        self._run_command(["update-ref", ref, new, expected_old or ""])

    # ID: 6a3f8d2c-9e1b-4b57-a4c6-2d8e5f0a9b13
    def merge_tree(self, ours: str, theirs: str) -> tuple[str, list[str]]:
        """Merge two commits without a working tree (``merge-tree
        --write-tree``). Returns the merged tree and the conflicted paths;
        a conflicted path's blob in the tree carries conflict markers."""
        result = subprocess.run(
            [
                "git",
                *SAFE_GIT_OPTIONS,
                "merge-tree",
                "--write-tree",
                "--name-only",
                "--no-messages",
                "-z",
                ours,
                theirs,
            ],
            cwd=self.repo_path,
            capture_output=True,
            text=True,
        )
        if result.returncode not in (0, 1):
            raise RuntimeError(f"Git command failed: {result.stderr}")
        tree, *paths = [p for p in result.stdout.split("\0") if p]
        return tree, sorted(set(paths))

    # ID: 1d8b4f6e-2c7a-4e95-b3f1-8a0c6d2e5b49
    def diff_names(self, base: str, head: str) -> list[str]:
        """Paths whose content differs between two commits."""
        out = self._run_raw(["diff", "--name-only", "-z", base, head])
        return [p for p in out.split("\0") if p]

    # ID: 8f2c6a1d-4e9b-4d73-a5e0-7b3d1f8c6a25
    def count_commits(self, base: str, head: str) -> int:
        """Non-merge commits reachable from ``head`` but not from ``base``."""
        return int(
            self._run_command(["rev-list", "--count", "--no-merges", f"{base}..{head}"])
        )

    # ID: 3e7a9c5b-6d1f-4b82-9c4e-0a5f2d8b1e63
    def push_ref(self, url: str, ref: str, branch: str, token: str | None) -> None:
        """Push ``ref`` to ``branch`` at ``url`` (no force). The token travels
        in the environment as an http header, never on the command line."""
        env = {"GIT_TERMINAL_PROMPT": "0"}
        if token:
            basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
            env.update(
                {
                    "GIT_CONFIG_COUNT": "1",
                    "GIT_CONFIG_KEY_0": "http.extraHeader",
                    "GIT_CONFIG_VALUE_0": f"Authorization: Basic {basic}",
                }
            )
        self._run_env(["push", "--quiet", url, f"{ref}:refs/heads/{branch}"], env)

    # ID: d1eee6ec-b584-49c4-8be2-0a9d7bd8ad47
    def tracked_changes(self) -> list[str]:
        """Tracked paths that differ from HEAD (index or working tree)."""
        out = self._run_raw(["status", "--porcelain", "-z", "--untracked-files=no"])
        return [e[3:] for e in out.split("\0") if len(e) > 3]

    # ID: 61b57041-9c69-48ea-bb35-7d428201a735
    def reset_hard_to_head(self) -> None:
        """Restore tracked files and the index to HEAD (untracked files stay)."""
        self._run_command(["reset", "--hard", "-q", "HEAD"])

    # ID: f7658d8e-47bc-44b7-b83a-301263687d19
    def changed_paths(self, pathspec: str) -> list[str]:
        """Repo-relative paths under pathspec that differ from HEAD in the
        index or working tree, untracked files included (porcelain -z)."""
        out = self._run_raw(
            ["status", "--porcelain", "-z", "--untracked-files=all", "--", pathspec]
        )
        entries = out.split("\0")
        paths: list[str] = []
        i = 0
        while i < len(entries):
            entry = entries[i]
            i += 1
            if len(entry) < 4:
                continue
            paths.append(entry[3:])
            if entry[0] in "RC":
                i += 1  # a rename/copy entry is followed by its source path
        return sorted(set(paths))

    # ID: 823668c8-17fc-4472-9d37-b22735b8d018
    def add(self, path: str | Path) -> None:
        """Stages a specific file."""
        self._run_command(["add", str(path)])

    # ID: 3acb0e63-e71b-4eba-a5ed-88e8e4eec35d
    def commit(self, message: str) -> None:
        """
        Commits all changes with the provided message.

        Stages all changes (``git add -A``) before committing. If the first
        commit attempt fails because a pre-commit hook modified files (hooks
        exit non-zero and rewrite staged content), stages again and retries
        once. This is the standard two-pass pattern required when pre-commit
        hooks auto-fix files.

        Intended for manual/CLI callers (governor-driven flows) that
        legitimately want to capture every working-tree change in a single
        commit. Autonomous workers must NOT use this — they must use
        ``commit_paths(paths, message)`` so their commits are scoped to
        declared files and cannot accidentally sweep in unrelated
        working-tree changes (debug edits, partial WIP, other workers'
        artifacts).
        """
        self._run_command(["add", "-A"])
        try:
            self._run_command(["commit", "-m", message])
        except RuntimeError as first_err:
            # Pre-commit hooks can modify files and exit non-zero on the first
            # pass. Stage their changes and retry exactly once.
            logger.info(
                "GitService: first commit attempt failed — "
                "re-staging after pre-commit hook modifications and retrying: %s",
                first_err,
            )
            self._run_command(["add", "-A"])
            self._run_command(["commit", "-m", message])

    # ID: 898f3694-920f-4915-b35b-61a143d39a6e
    def restore_paths(self, paths: list[str], source: str = "HEAD") -> list[str]:
        """Restore ``paths`` -- index AND working tree -- to ``source`` (#871).

        The rollback primitive behind ``rollback_proposal`` (ADR-101 D3).
        For each path that exists in ``source`` both the staged copy and the
        working copy are restored from it, so a mutation that was already
        ``git add``-ed is reverted too (``git checkout -- <paths>`` restored
        from the index, which by then held the mutation). A path absent from
        ``source`` was created by the action: it is unstaged and its
        untracked file removed (ignored files are left alone). Paths not
        listed are never touched, so unrelated staged or unstaged edits
        survive.

        Returns the listed paths that still differ from ``source`` afterwards
        (index, working tree, or a leftover untracked file) -- empty when
        the restore is verified. Raises RuntimeError when git fails.
        """
        if not paths:
            logger.debug("GitService.restore_paths: no paths to restore")
            return []
        in_source = set(
            self._run_command(
                ["ls-tree", "-r", "--name-only", source, "--", *paths]
            ).splitlines()
        )
        restore = [p for p in paths if p in in_source]
        created = [p for p in paths if p not in in_source]
        if restore:
            self._run_command(
                [
                    "restore",
                    f"--source={source}",
                    "--staged",
                    "--worktree",
                    "--",
                    *restore,
                ]
            )
        if created:
            self._run_command(
                ["rm", "--cached", "-q", "--ignore-unmatch", "--", *created]
            )
            self._run_command(["clean", "-f", "-q", "--", *created])

        residue = set(
            self._run_command(
                ["diff", "--name-only", source, "--", *paths]
            ).splitlines()
        )
        residue |= set(
            self._run_command(
                ["diff", "--cached", "--name-only", source, "--", *paths]
            ).splitlines()
        )
        if created:
            residue |= set(
                self._run_command(
                    ["ls-files", "--others", "--exclude-standard", "--", *created]
                ).splitlines()
            )
        residue.discard("")
        logger.info(
            "GitService.restore_paths: restored %d, removed %d, residue %d (source %s)",
            len(restore),
            len(created),
            len(residue),
            source[:12],
        )
        return sorted(residue)

    def _get_staged_paths(self) -> set[str]:
        """Return paths currently staged in the index (git diff --cached --name-only)."""
        output = self._run_command(["diff", "--cached", "--name-only"])
        return {line for line in output.splitlines() if line}

    # ID: 2055eaae-98c7-499d-ab38-9a976090c8a0
    def commit_paths(
        self,
        paths: list[str],
        message: str,
        *,
        identity: tuple[str, str] | None = None,
        author: tuple[str, str] | None = None,
    ) -> None:
        """
        Stages and commits exactly the given paths.

        ``identity`` (name, email) sets both author and committer for this
        commit only (``git -c user.name -c user.email``). Callers committing
        bytes CORE produced autonomously pass ``autonomous_identity()``
        (#951 / ADR-101 D1); without it the process's git identity applies.
        ``author`` (name, email) overrides the author alone (``--author``):
        a proposal's producer wrote the bytes, CORE committed them
        (ADR-168 Amendment 2026-10-10 A6).

        Used by ProposalExecutor's success branches per ADR-021 D3. Mirrors
        the two-pass retry pattern in `commit` for pre-commit hook
        auto-modifications.

        ADR-129 D1: two-layer protection against staging contamination.

        Layer 1 — early check: before staging anything, verifies that the
        index contains no paths outside the production set. A concurrent
        session that has staged work would otherwise be swept into the
        autonomous commit, silently violating ADR-101 D1. The check raises
        rather than clears — clearing would destroy the session's staged
        work; raising makes the violation visible so the operator can commit
        or restore their staged changes before the next daemon cycle.

        Layer 2 — structural restriction: the commit command passes the
        production paths as a pathspec (``git commit -m msg -- p1 p2 …``).
        This tells git to commit only the staged changes for those specific
        paths, regardless of what else is in the index. Belt-and-suspenders:
        even if something slips into staging in the nanosecond window between
        the check and the ``git add``, the pathspec ensures only production
        bytes enter the commit object.
        """
        if not paths:
            raise ValueError(
                "commit_paths requires at least one path; an autonomous "
                "proposal that resolved to no files is malformed"
            )

        # ADR-129 D1 Layer 1: early contamination check.
        staged = self._get_staged_paths()
        production = set(paths)
        extra = staged - production
        if extra:
            extra_sample = sorted(extra)[:3]
            raise StagingContaminationError(
                f"ADR-129 D1: staging area has {len(extra)} path(s) outside "
                f"the declared production set — refusing autonomous commit to "
                f"prevent authorship contamination. Commit or restore staged "
                f"work first: {extra_sample}"
                f"{'...' if len(extra) > 3 else ''}"
            )

        # ADR-129 D1 Layer 2: pathspec-restricted commit.
        who = (
            ["-c", f"user.name={identity[0]}", "-c", f"user.email={identity[1]}"]
            if identity is not None
            else []
        )
        by = [f"--author={author[0]} <{author[1]}>"] if author is not None else []
        self._run_command(["add", "--", *paths])
        try:
            self._run_command([*who, "commit", *by, "-m", message, "--", *paths])
        except RuntimeError as first_err:
            logger.info(
                "GitService.commit_paths: first commit attempt failed — "
                "re-staging after pre-commit hook modifications and retrying: %s",
                first_err,
            )
            self._run_command(["add", "--", *paths])
            self._run_command([*who, "commit", *by, "-m", message, "--", *paths])

    # ID: c4b41786-639d-40e3-bba2-858baffa7802
    def get_recent_commits(self, n: int = _CFG_GIT.recent_commits_n) -> list[str]:
        """
        Returns the last n commit summaries (oneline, no merges).
        Used by SystemContextGatherer for change context (Dimension 5).
        """
        try:
            output = self._run_command(["log", f"-{n}", "--oneline", "--no-merges"])
            return output.splitlines() if output else []
        except RuntimeError:
            return []

    # ID: ff02b770-4928-4a10-9358-c6df84ff091f
    def get_diff_stat(self, base: str = "HEAD~5", target: str = "HEAD") -> str:
        """
        Returns the diffstat between two refs.
        Used by SystemContextGatherer for change context (Dimension 5).
        """
        try:
            return self._run_command(["diff", "--stat", base, target])
        except RuntimeError:
            return ""

    # ID: b84fb516-77dd-44eb-a7bc-8ebbbfcbfcb6
    def get_changed_files_log(self, n: int = _CFG_GIT.changed_files_log_n) -> list[str]:
        """
        Returns filenames touched in the last n commits (Python files only).
        Used by SystemContextGatherer for change context (Dimension 5).
        """
        try:
            output = self._run_command(
                ["log", "--name-only", "--pretty=format:", f"-{n}"]
            )
            return [
                line.strip()
                for line in output.splitlines()
                if line.strip() and line.strip().endswith(".py")
            ]
        except RuntimeError:
            return []

    # ID: 9f1e8c4a-5b73-4d29-a6f0-2c8e7b5d1a93
    def first_seen_date(self, rel_path: str) -> date | None:
        """Return the date the file at *rel_path* was first added to git, or None.

        Runs ``git log --follow --diff-filter=A --format=%aI -- <rel_path>`` and parses
        the OLDEST author-date returned. git log outputs in reverse chrono
        order; the last line is the oldest matching commit, which for the
        --diff-filter=A filter is the original add (re-adds after deletion
        appear later in chrono and earlier in the output). Used by
        ROW4_NAMING coherence check (per ADR-073 D6 / topology §10.2) to
        derive the grandfather signal — artifacts whose first-seen date
        predates topology paper acceptance are permitted regardless of
        D-text naming coverage.

        Fail-soft: returns None on git error, missing file, unparseable date,
        or any other failure. The caller (ROW4_NAMING) treats "unknown
        first-seen" as ungrandfathered.

        ``--follow`` traces renames: without it a file renamed after the
        cut-off looked newly created (``workers/audit_sensor_cli.yaml``:
        renamed 2026-05-29, first added 2026-03-13; CCC run 6558a043).
        """
        try:
            output = self._run_command(
                ["log", "--follow", "--diff-filter=A", "--format=%aI", "--", rel_path]
            )
        except RuntimeError:
            return None
        lines = output.splitlines() if output else []
        if not lines:
            return None
        oldest = lines[-1]
        try:
            return date.fromisoformat(oldest[:10])
        except ValueError:
            return None

    # ID: 02292795-6049-437f-87c8-5c9453a298d4
    def adr_refs_in_history(self, rel_path: str, limit: int = 200) -> list[str] | None:
        """ADR ids (``ADR-NNN``) cited in the messages of the last *limit*
        commits that touched *rel_path*, most cited first.

        Step 0 "was it already decided?" (ADR-168 Amendment 2026-10-10 R4).
        None on git failure, so "could not read history" never reads as
        "no decision touches this file"; [] for a file with no such commits.
        """
        try:
            output = self._run_command(
                ["log", "--follow", f"-{limit}", "--format=%B", "--", rel_path]
            )
        except RuntimeError:
            return None
        counts: dict[str, int] = {}
        for number in re.findall(r"\bADR-(\d{2,4})\b", output or ""):
            ref = f"ADR-{int(number):03d}"
            counts[ref] = counts.get(ref, 0) + 1
        return sorted(counts, key=lambda ref: (-counts[ref], ref))

    # ID: 30850674-c7bb-4042-b2e8-1acb2a5c48ad
    def changed_since(self, rel_path: str, since: datetime) -> bool:
        """True when *rel_path* was committed after *since* or has uncommitted
        changes. Fail-closed: any git failure counts as changed.

        Used by CCC triage carry-forward (ADR-067 note 2026-10-10): a
        dismissal holds only while its documents are unchanged.
        """
        try:
            last = self._run_command(["log", "-1", "--format=%cI", "--", rel_path])
            dirty = self._run_command(["status", "--porcelain", "--", rel_path])
        except RuntimeError:
            return True
        if dirty:
            return True
        if not last:
            return True
        try:
            committed = datetime.fromisoformat(last.strip())
        except ValueError:
            return True
        return committed > since

    # ID: 2204a851-0f11-495b-be3d-c0af82bb13ee
    def create_worktree(self, sha: str) -> ScopedGitService:
        """
        Create a hermetic git worktree rooted at `sha` for action execution.

        Path: SANDBOX_PARENT/SANDBOX_PREFIX<uuid4>/. Uses --detach so no
        branch is created. Returns a ScopedGitService wrapping the worktree;
        the caller MUST call cleanup() (or use as a context manager). Any
        leaked worktrees are reclaimed by sweep_orphan_worktrees() on the
        next daemon boot.

        ADR-071 D2.2 Phase 1.
        """
        sandbox_parent = PathResolver(self.repo_path).tmp_dir
        sandbox_parent.mkdir(parents=True, exist_ok=True)
        worktree_path = sandbox_parent / f"{SANDBOX_PREFIX}{uuid.uuid4().hex}"
        # Locked with its owner's pid: another process's boot sweep must never
        # remove a sandbox in use (a live sandbox swept mid-action made git
        # fall through to the main repository and an approved patch apply to
        # nothing — proposal da93593b, 2026-10-10).
        self._run_command(
            [
                "worktree",
                "add",
                "--detach",
                "--lock",
                "--reason",
                f"{_SANDBOX_LOCK_PREFIX}{os.getpid()}",
                str(worktree_path),
                sha,
            ]
        )
        logger.info(
            "GitService: created worktree %s at sha %s",
            worktree_path,
            sha[:12],
        )
        return ScopedGitService(worktree_path, parent=self)

    # ------------------------------------------------------------------
    # Async git operations — sanctuary for Will workers
    # ------------------------------------------------------------------

    async def _run_async(self, command: list[str]) -> tuple[int, str, str]:
        """Run a git command asynchronously. Returns (returncode, stdout, stderr)."""
        proc = await asyncio.create_subprocess_exec(
            "git",
            *SAFE_GIT_OPTIONS,
            *command,
            cwd=self.repo_path,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate()
        assert proc.returncode is not None  # guaranteed after communicate()
        return proc.returncode, stdout.decode(), stderr.decode()

    # ID: 8aa5e389-085c-4504-9893-886df100198e
    async def has_commit(self, sha: str) -> bool:
        """Return True if this clone's object store holds commit ``sha``.

        Runs ``git cat-file -e <sha>^{commit}``. A clone that never fetched
        a commit cannot say whether it is reachable: absence here is not
        evidence of an orphan. Used by CommitReachabilityAuditor.
        """
        rc, _, _ = await self._run_async(["cat-file", "-e", f"{sha}^{{commit}}"])
        return rc == 0

    # ID: 2ac7d7ba-e892-4858-b4ef-8f5f1c8094e5
    async def is_commit_on_branch(self, sha: str) -> bool:
        """Return True if sha is reachable from at least one branch.

        Runs ``git branch --contains <sha>``. A non-empty stdout means the
        commit is on a branch; empty stdout means it is orphaned.
        Used by CommitReachabilityAuditor (ADR-019 D1).
        """
        rc, stdout, _ = await self._run_async(["branch", "--contains", sha])
        return rc == 0 and bool(stdout.strip())

    # ID: 29e23c01-dd18-450b-b36a-1a0ac4ad5c24
    async def get_commit_meta(self, sha: str) -> dict[str, str]:
        """Return subject / author / date for a commit SHA.

        Runs ``git show -s --format=%s%n%an%n%cI <sha>``. Returns a sentinel
        subject when the object is no longer in the store (already gc'd).
        Used by CommitReachabilityAuditor to preserve orphan metadata before
        the object is pruned (#658).
        """
        rc, stdout, _ = await self._run_async(
            ["show", "-s", "--format=%s%n%an%n%cI", sha]
        )
        if rc != 0:
            return {"commit_subject": "<object not in store — gc'd before reconcile>"}
        lines = stdout.splitlines()
        return {
            "commit_subject": lines[0] if len(lines) > 0 else "",
            "commit_author": lines[1] if len(lines) > 1 else "",
            "commit_date": lines[2] if len(lines) > 2 else "",
        }

    # ID: 54c084b9-20ce-472e-abbf-45278c709d5b
    async def diff_file_names(self, pre_sha: str, post_sha: str) -> list[str] | None:
        """Return paths changed between two SHAs, or None on git failure.

        Runs ``git diff --name-only <pre_sha> <post_sha>``. Returns None
        rather than raising so callers can skip on failure without posting
        false-positive findings.

        This is a *range* diff: it includes every commit reachable between
        the two SHAs, not just one. #811 -- ADR-101 D1's authorship
        invariant binds to a single commit's diff ("every commit's diff
        contains only bytes its author produced"), and ADR-101 D2 / D7
        establish that a proposal produces at most one commit. Use
        :meth:`diff_file_names_for_commit` when the two SHAs are not
        guaranteed adjacent -- e.g. auditing a proposal's own commit for
        authorship contamination, where an unrelated commit landing between
        capture of ``pre_sha`` and the proposal's own ``post_sha`` must not
        be misattributed to the proposal.
        """
        rc, stdout, stderr = await self._run_async(
            ["diff", "--name-only", pre_sha, post_sha]
        )
        if rc != 0:
            logger.warning(
                "GitService.diff_file_names: git diff failed for %s..%s: %s",
                pre_sha,
                post_sha,
                stderr.strip(),
            )
            return None
        return [f for f in stdout.strip().splitlines() if f]

    # ID: c8dc070c-86a7-446b-b376-67dfc692599e
    async def diff_file_names_for_commit(self, sha: str) -> list[str] | None:
        """Return paths changed by exactly one commit, or None on git failure.

        Runs ``git diff --name-only <sha>^ <sha>`` -- the commit's own diff
        against its immediate parent, regardless of how many other commits
        exist between it and some earlier reference SHA. #811: unlike
        :meth:`diff_file_names`, this cannot include bytes from a commit
        that merely landed nearby in history; it can only ever report the
        one commit's own tree delta, matching ADR-101 D1's per-commit
        authorship invariant exactly.
        """
        rc, stdout, stderr = await self._run_async(
            ["diff", "--name-only", f"{sha}^", sha]
        )
        if rc != 0:
            logger.warning(
                "GitService.diff_file_names_for_commit: git diff failed for "
                "%s^..%s: %s",
                sha,
                sha,
                stderr.strip(),
            )
            return None
        return [f for f in stdout.strip().splitlines() if f]

    # ID: 7990798e-4c6b-4aff-a8ce-26f7f1f9d480
    def sweep_orphan_worktrees(self) -> int:
        """
        Remove any sandbox worktrees left behind by crashed actions.

        Lists worktrees registered against this repo, removes those whose
        path lives directly under SANDBOX_PARENT with the SANDBOX_PREFIX
        **and whose owning process is gone** (lock reason ``core-sandbox
        pid=N`` with no live process N; an unlocked sandbox predates owner
        locks), and prunes the administrative entries. A sandbox still being
        created (git's own lock) or owned by a live process is left alone:
        every worker boots this sweep, and a live sandbox removed mid-action
        made its git commands fall through to the main repository. Returns the count removed.
        Safe to call on daemon boot; failures are logged and swallowed so
        ignition is never blocked.

        ADR-071 D2.2 Phase 1.
        """
        try:
            output = self._run_command(["worktree", "list", "--porcelain"])
        except RuntimeError as exc:
            logger.warning("GitService.sweep_orphan_worktrees: list failed: %s", exc)
            return 0

        sandbox_parent = PathResolver(self.repo_path).tmp_dir
        removed = 0
        for path_str, lock_reason in _worktree_entries(output):
            path = Path(path_str)
            if path.parent != sandbox_parent or not path.name.startswith(
                SANDBOX_PREFIX
            ):
                continue
            if not _sandbox_owner_gone(lock_reason):
                logger.debug(
                    "GitService: sandbox %s is in use (%s); not swept",
                    path_str,
                    lock_reason,
                )
                continue
            try:
                # Double force removes a locked worktree (its owner is gone).
                self._run_command(
                    ["worktree", "remove", "--force", "--force", path_str]
                )
                removed += 1
                logger.info("GitService: removed orphan worktree %s", path_str)
            except RuntimeError as exc:
                logger.warning(
                    "GitService: failed to remove orphan worktree %s: %s",
                    path_str,
                    exc,
                )

        try:
            self._run_command(["worktree", "prune"])
        except RuntimeError as exc:
            logger.debug("GitService.sweep_orphan_worktrees: prune failed: %s", exc)

        return removed

    # ------------------------------------------------------------------
    # Isolated consequence-chain demo — disposable clone (ADR-155 D2/D3)
    # ------------------------------------------------------------------

    # ID: bc0e4718-eea3-45aa-a909-a19f1d691d77
    def create_disposable_clone(self, head_sha: str, dest: Path) -> GitService:
        """Create an isolated local clone of this repo at ``head_sha`` (ADR-155 D2).

        Uses ``git clone --no-hardlinks`` so the clone's object store is a
        physical copy — never hardlinks into this repo's ``.git/objects`` —
        because the clone must be able to outlive, and never write back
        into, the source repository's object database. Checks out exactly
        ``head_sha`` (detached) so the clone is pinned to the caller's
        captured baseline regardless of what the source's default branch
        points at, then removes the ``origin`` remote so the clone can
        never fetch from or push to the source. Returns a ``GitService``
        bound to the clone.
        """
        dest = Path(dest)
        self._run_command(["clone", "--no-hardlinks", str(self.repo_path), str(dest)])
        clone = GitService(dest)
        clone._run_command(["checkout", "--detach", head_sha])
        clone._run_command(["remote", "remove", "origin"])
        logger.info(
            "GitService: created disposable clone %s at %s (no remote)",
            dest,
            head_sha[:12],
        )
        return clone

    # ID: ecb6813c-e14f-4b1d-8829-d99af17e70c5
    def clone_has_no_remote(self) -> bool:
        """Return True if this repo has zero configured remotes (ADR-155 D2)."""
        output = self._run_command(["remote"])
        return output.strip() == ""

    @staticmethod
    # ID: 10333247-858b-452b-abd6-d0ac8ed1e882
    def marker_checked_resolve(path: Path, run_id: str, expected_root: Path) -> Path:
        """Validate that ``path`` is a legitimate, marker-confirmed disposable run
        directory and return its resolved location — **removing nothing** (ADR-155 D3).

        This is the guard half of :meth:`marker_checked_remove`, extracted so a
        caller can validate-and-preview (e.g. ``core-admin demo cleanup`` without
        ``--write``) using the *identical* checks that gate an actual removal.

        Refuses (raises ``ValueError``) unless every one of these holds:

        - ``run_id`` contains no wildcard or env-var-expansion characters
          (``$ % * ? [``) — defense in depth against an unresolved shell
          expansion reaching this call.
        - ``path`` exists and is not itself a symlink (no escape via a
          redirected directory).
        - ``path`` resolves to exactly ``expected_root/runs/<run_id>`` — not
          merely somewhere underneath it. This single equality check is what
          rejects a wrong parent, a root/``/`` target, and the source-repo
          path in one guard: none of those can ever equal that exact,
          deep, run-scoped path.
        - A marker file (``DEMO_RUN_MARKER_FILENAME``) exists directly
          inside ``path`` and its content is exactly ``run_id``.
        """
        if any(c in run_id for c in ("$", "%", "*", "?", "[")):
            raise ValueError(
                f"marker_checked cleanup refused: run_id contains an unsafe "
                f"character: {run_id!r}"
            )

        if not path.exists():
            raise ValueError(
                f"marker_checked cleanup refused: target does not exist: {path}"
            )

        if path.is_symlink():
            raise ValueError(
                f"marker_checked cleanup refused: target is a symlink: {path}"
            )

        resolved = path.resolve()
        expected = (expected_root.resolve() / "runs" / run_id).resolve()
        if resolved != expected:
            raise ValueError(
                f"marker_checked cleanup refused: {resolved} does not match the "
                f"expected run directory {expected}"
            )

        marker_path = resolved / DEMO_RUN_MARKER_FILENAME
        if not marker_path.is_file():
            raise ValueError(
                f"marker_checked cleanup refused: missing marker file at {marker_path}"
            )
        marker_content = marker_path.read_text(encoding="utf-8").strip()
        if marker_content != run_id:
            raise ValueError(
                f"marker_checked cleanup refused: marker content {marker_content!r} "
                f"does not match run_id {run_id!r}"
            )

        return resolved

    @staticmethod
    # ID: c88cd033-199e-4fd3-b857-4da0826c0b94
    def marker_checked_remove(path: Path, run_id: str, expected_root: Path) -> None:
        """Remove ``path`` only after :meth:`marker_checked_resolve` confirms it is a
        legitimate, marker-confirmed disposable run directory (ADR-155 D3).

        Delegates every guard to :meth:`marker_checked_resolve` (single source of
        the escape/marker/parent/root checks), then — and only then — calls
        ``shutil.rmtree`` on the single resolved path. No wildcards, no glob, no
        broad recursive target.
        """
        resolved = GitService.marker_checked_resolve(path, run_id, expected_root)
        shutil.rmtree(resolved)
        logger.info(
            "GitService.marker_checked_remove: removed %s (run_id=%s)", resolved, run_id
        )


# ID: ea3110a9-3a63-402f-af22-61f1860eff2b
class ScopedGitService(GitService):
    """GitService bound to a temporary git worktree (ADR-071 D2.2 Phase 1).

    Inherits every GitService operation; because `self.repo_path` points at
    the worktree, all commands execute against the sandbox rather than the
    main tree. The caller is responsible for `cleanup()` — either directly
    or via context-manager use — once execution finishes.
    """

    def __init__(self, worktree_path: Path, parent: GitService):
        super().__init__(worktree_path)
        self._parent = parent
        self._cleaned_up = False

    def _run_command(self, command: list[str], cwd: Path | None = None) -> str:
        """Refuse when the sandbox has vanished, instead of letting git
        discover the enclosing main repository and act on it."""
        if not (self.repo_path / ".git").exists():
            raise RuntimeError(
                f"Sandbox worktree {self.repo_path} has vanished (no .git); "
                "refusing to run git, which would act on the enclosing repository."
            )
        return super()._run_command(command, cwd=cwd)

    # ID: 375faa32-d545-47ee-9fdb-3894b425de5a
    def cleanup(self) -> None:
        """
        Remove the worktree. Idempotent. Uses `git worktree remove --force`
        which discards any uncommitted changes in the sandbox — intentional,
        because the caller is expected to copy out wanted changes before
        cleanup.
        """
        if self._cleaned_up:
            return
        try:
            self._parent._run_command(
                ["worktree", "remove", "--force", "--force", str(self.repo_path)]
            )
        except RuntimeError as exc:
            logger.warning(
                "ScopedGitService.cleanup: git worktree remove failed (%s); "
                "falling back to rmtree on %s",
                exc,
                self.repo_path,
            )
            if self.repo_path.exists():
                shutil.rmtree(self.repo_path, ignore_errors=True)
        finally:
            self._cleaned_up = True
            logger.info("ScopedGitService: cleaned up worktree %s", self.repo_path)

    def __enter__(self) -> ScopedGitService:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.cleanup()


def _worktree_entries(porcelain: str) -> list[tuple[str, str | None]]:
    """(path, lock reason or None) for each entry of ``git worktree list --porcelain``.

    A locked entry carries a ``locked`` line, with the reason when one was given.
    """
    entries: list[tuple[str, str | None]] = []
    for block in porcelain.strip().split("\n\n"):
        path: str | None = None
        reason: str | None = None
        for line in block.splitlines():
            if line.startswith("worktree "):
                path = line[len("worktree ") :].strip()
            elif line == "locked" or line.startswith("locked "):
                reason = line[len("locked") :].strip() or "locked"
        if path is not None:
            entries.append((path, reason))
    return entries


def _sandbox_owner_gone(lock_reason: str | None) -> bool:
    """Whether a sandbox may be swept: unlocked (pre-lock leftover), or locked
    by a ``core-sandbox pid=N`` whose process no longer exists."""
    if lock_reason is None:
        return True
    if not lock_reason.startswith(_SANDBOX_LOCK_PREFIX):
        return False  # git's own lock (being created) or a lock we do not own
    try:
        pid = int(lock_reason[len(_SANDBOX_LOCK_PREFIX) :])
    except ValueError:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False  # exists, owned by another account
    return False
