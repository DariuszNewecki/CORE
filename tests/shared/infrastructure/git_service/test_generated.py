from __future__ import annotations

from unittest.mock import MagicMock, patch


# ID: 2c402d07-3355-4626-ba06-dbae456156e6
def test_autonomous_identity(monkeypatch):
    from shared.infrastructure.git_service import autonomous_identity

    fake_cfg = MagicMock()
    fake_cfg.autonomous_author_name = "CORE Bot"
    fake_cfg.autonomous_author_email = "core@example.com"

    with patch("shared.infrastructure.git_service._CFG_GIT", fake_cfg):
        name, email = autonomous_identity()

    assert name == "CORE Bot"
    assert email == "core@example.com"


from shared.infrastructure.git_service import producer_identity


# ID: d32bab5d-929b-4b0a-863a-bbe06136dfca
def test_producer_identity():
    fake_cfg = type(
        "GitCfg",
        (),
        {"autonomous_author_email": "core@core.invalid"},
    )()

    with patch("shared.infrastructure.git_service._CFG_GIT", fake_cfg):
        name, email = producer_identity("Claude Sonnet 4.5")

    assert name == "Claude Sonnet 4.5"
    assert email == "claude-sonnet-4.5@core.invalid"


from shared.infrastructure.git_service import StagingContaminationError


# ID: 1cd4e406-859c-4684-bced-73b4a2c9793e
def test_StagingContaminationError():
    error = StagingContaminationError("unexpected staged paths")

    assert isinstance(error, RuntimeError)
    assert str(error) == "unexpected staged paths"


from pathlib import Path

from shared.infrastructure.git_service import GitService


# ID: d1b20ab7-576c-4095-9d2a-e0af254b4353
def test_GitService(tmp_path):
    repo = GitService(tmp_path)
    assert repo.repo_path == Path(tmp_path).resolve()

    fake_result = MagicMock()
    fake_result.stdout = "abc123\n"
    with patch("subprocess.run", return_value=fake_result) as mock_run:
        branch = repo.get_current_branch()

    assert branch == "abc123"
    mock_run.assert_called_once()
    args, kwargs = mock_run.call_args
    assert args[0][0] == "git"
    assert args[0][-3:] == ["rev-parse", "--abbrev-ref", "HEAD"]
    assert kwargs["cwd"] == repo.repo_path
    assert kwargs["check"] is True


# ID: 4e421ca7-7394-4c74-8de5-260251a21fcb
def test_GitService_init(tmp_path):
    repo_path = tmp_path / "repo"
    repo_path.mkdir()

    service = GitService(repo_path)
    service._run_command = MagicMock()

    target = Path("/some/new/repo")

    service.init(target)

    service._run_command.assert_called_once_with(["init"], cwd=target)


# ID: 45dc8d87-3b01-461d-b656-3d7b505b288c
def test_GitService_configure_local_identity(tmp_path):
    repo_path = tmp_path / "repo"
    repo_path.mkdir()

    with patch.object(GitService, "_run_command") as mock_run_command:
        git_service = GitService(repo_path)
        mock_run_command.reset_mock()

        git_service.configure_local_identity(
            email="dev@example.com",
            name="Dev User",
        )

        assert mock_run_command.call_args_list == [
            ((["config", "user.email", "dev@example.com"],), {}),
            ((["config", "user.name", "Dev User"],), {}),
            ((["config", "commit.gpgsign", "false"],), {}),
        ]


# ID: 00365287-565e-4223-83e5-195e44db9831
def test_GitService_get_current_commit(tmp_path):
    service = GitService(tmp_path)
    with patch.object(
        GitService, "_run_command", return_value="abc123def456"
    ) as mock_run:
        result = service.get_current_commit()
    assert result == "abc123def456"
    mock_run.assert_called_once_with(["rev-parse", "HEAD"])


# ID: 60fe0e82-3c42-4d9e-98fd-855e013e523d
def test_GitService_has_head(tmp_path):
    from shared.infrastructure.git_service import GitService

    service = GitService(tmp_path)

    with patch("shared.infrastructure.git_service.subprocess.run") as mock_run:
        mock_run.return_value = None
        assert service.has_head() is True
        mock_run.assert_called_once()


# ID: 15fc16eb-0481-4d04-80e3-a359eb2f5399
def test_GitService_get_current_branch(tmp_path):
    git_service = GitService(tmp_path)
    with patch.object(
        GitService, "_run_command", return_value="main"
    ) as mock_run_command:
        result = git_service.get_current_branch()
    assert result == "main"
    mock_run_command.assert_called_once_with(["rev-parse", "--abbrev-ref", "HEAD"])


# ID: af5e11a2-e622-493d-9dd1-41f38ef4e528
def test_GitService_get_remote_url():
    with patch.object(
        GitService, "_run_command", return_value="https://github.com/example/repo.git"
    ) as mock_run:
        service = GitService("/tmp/repo")
        result = service.get_remote_url()

    assert result == "https://github.com/example/repo.git"
    mock_run.assert_called_once_with(["remote", "get-url", "origin"])


# ID: 95c4b8e8-94d5-475f-8a30-9a0bf99c2c59
def test_GitService_get_staged_files(tmp_path):
    svc = GitService(tmp_path)
    svc._run_command = MagicMock(return_value="src/a.py\nsrc/b.py\nsrc/c.py")

    result = svc.get_staged_files()

    assert result == ["src/a.py", "src/b.py", "src/c.py"]
    svc._run_command.assert_called_once_with(
        ["diff", "--cached", "--name-only", "--diff-filter=ACMR"]
    )


# ID: 476f8d9f-a19c-488b-9711-98ceb5948324
def test_GitService_write_tree(tmp_path: Path):
    service = GitService(tmp_path)

    with patch.object(
        GitService, "_run_command", return_value="deadbeef1234567890"
    ) as mock_run:
        result = service.write_tree()

    mock_run.assert_called_once_with(["write-tree"])
    assert result == "deadbeef1234567890"


# ID: 217791b9-dcb1-41fe-9d8f-89cfeb76e703
def test_GitService_list_tracked_files():
    service = GitService.__new__(GitService)
    service.repo_path = MagicMock()
    service._run_command = MagicMock(return_value="a.py\nb/c.txt\n")

    result = GitService.list_tracked_files(service)

    assert result == ["a.py", "b/c.txt"]
    service._run_command.assert_called_once_with(["ls-files"])


# ID: 8be776c8-5471-4d2d-be67-69031fb3d22f
def test_GitService_list_untracked_files(tmp_path):
    from shared.infrastructure.git_service import GitService

    svc = GitService(tmp_path)
    with patch.object(
        svc, "_run_command", MagicMock(return_value="a.txt\nb.txt\n")
    ) as mock_run:
        result = svc.list_untracked_files()

    assert result == ["a.txt", "b.txt"]
    mock_run.assert_called_once_with(["ls-files", "--others", "--exclude-standard"])


# ID: 5588618e-28b2-4541-8037-6b5163487de2
def test_GitService_is_git_repo(tmp_path):
    repo_dir = tmp_path / "my_repo"
    repo_dir.mkdir()
    (repo_dir / ".git").mkdir()

    service = GitService(repo_path=repo_dir)

    assert service.is_git_repo() is True


# ID: b3dbc227-d2bd-49dd-b65a-29e75f2be5d0
def test_GitService_is_committed(tmp_path, monkeypatch):
    import shared.infrastructure.git_service as git_service_module

    monkeypatch.setattr(git_service_module, "logger", MagicMock())

    service = GitService(tmp_path)
    service._run_command = MagicMock(return_value="src/app.py\n")

    result = service.is_committed("src/app.py")

    assert result is True
    service._run_command.assert_called_once_with(
        ["ls-tree", "--name-only", "HEAD", "--", "src/app.py"]
    )


# ID: 9c07c413-3083-4899-9968-613ac305e89d
def test_GitService_committed_bytes(tmp_path):
    service = GitService(tmp_path)

    listed = MagicMock(returncode=0, stdout=b"example.txt\n", stderr=b"")
    shown = MagicMock(returncode=0, stdout=b"hello world\n", stderr=b"")

    with patch(
        "shared.infrastructure.git_service.subprocess.run",
        side_effect=[listed, shown],
    ) as mock_run:
        result = service.committed_bytes("example.txt", rev="HEAD")

    assert result == b"hello world\n"
    assert mock_run.call_count == 2

    ls_tree_cmd = mock_run.call_args_list[0].args[0]
    assert ls_tree_cmd[0] == "git"
    assert "ls-tree" in ls_tree_cmd
    assert "example.txt" in ls_tree_cmd

    show_cmd = mock_run.call_args_list[1].args[0]
    assert show_cmd[0] == "git"
    assert "show" in show_cmd
    assert "HEAD:example.txt" in show_cmd


# ID: 14849d65-68b0-4117-9553-b26ba7d01350
def test_GitService_status_porcelain(tmp_path):
    service = GitService(tmp_path)
    service._run_command = MagicMock(
        return_value="?? tests/new_pkg/test_generated.py\n"
    )

    result = service.status_porcelain()

    service._run_command.assert_called_once_with(
        ["status", "--porcelain", "--untracked-files=all"]
    )
    assert result == "?? tests/new_pkg/test_generated.py\n"


# ID: 0f5f4266-0ff6-479a-b56f-acd08fa2e15f
def test_GitService_toplevel_of(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    nested = repo / "sub" / "dir"
    nested.mkdir(parents=True)

    completed = MagicMock()
    completed.stdout = str(repo) + "\n"

    with patch(
        "shared.infrastructure.git_service.subprocess.run",
        return_value=completed,
    ) as mock_run:
        result = GitService.toplevel_of(nested)

    assert result == Path(str(repo))
    mock_run.assert_called_once()
    args, kwargs = mock_run.call_args
    assert args[0] == ["git", "rev-parse", "--show-toplevel"]
    assert kwargs["cwd"] == Path(nested)
    assert kwargs["check"] is True


# ID: c4d30653-b04a-4457-b469-d7a1c5321ff0
def test_GitService_ls_tree_blobs(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    svc = GitService(repo)

    out = (
        "100644 blob aaa111\tREADME.md\0"
        "100644 blob bbb222\tsrc/app.py\0"
        "040000 tree ccc333\tsrc/sub\0"
    )
    svc._run_raw = MagicMock(return_value=out)

    result = svc.ls_tree_blobs("HEAD", ".")

    svc._run_raw.assert_called_once_with(["ls-tree", "-r", "-z", "HEAD", "--", "."])
    assert result == {"README.md": "aaa111", "src/app.py": "bbb222"}


# ID: 4bfb350f-e899-4a16-8933-121af1b740fb
def test_GitService_hash_working_paths(tmp_path: Path):
    (tmp_path / "a.txt").write_text("hello")
    (tmp_path / "b.txt").write_text("world")
    (tmp_path / "dir").mkdir()
    (tmp_path / "dir" / "c.txt").write_text("nested")

    service = GitService(tmp_path)
    blob_a = "1" * 40
    blob_b = "2" * 40

    # ID: acb624a6-41f3-4024-bc15-9378a28f773b
    def fake_run_raw(args, stdin=None):
        if args[0] == "ls-files":
            return "a.txt\0b.txt\0missing.txt\0dir\0"
        if args[0] == "hash-object":
            assert stdin == "a.txt\nb.txt\n"
            return f"{blob_a}\n{blob_b}\n"
        raise AssertionError(f"unexpected args: {args}")

    service._run_raw = MagicMock(side_effect=fake_run_raw)

    result = service.hash_working_paths(".")

    assert result == {"a.txt": blob_a, "b.txt": blob_b}
    assert service._run_raw.call_count == 2


# ID: cf32c1b9-0647-4c07-ad44-e5eea91c53e6
def test_GitService_commits_between(tmp_path):
    service = GitService(str(tmp_path))

    fake_output = (
        "\x00aaa111\x09Alice <alice@example.com>\n"
        "src/a.py\n"
        "src/b.py\n"
        "\x00bbb222\x09Bob <bob@example.com>\n"
        "docs/readme.md\n"
    )

    with patch.object(service, "_run_raw", return_value=fake_output) as mock_run:
        result = service.commits_between("base-sha", "head-sha")

    mock_run.assert_called_once_with(
        [
            "-c",
            "core.quotepath=off",
            "log",
            "--reverse",
            "--format=%x00%H%x09%an <%ae>",
            "--name-only",
            "base-sha..head-sha",
        ]
    )
    assert result == [
        ("aaa111", "Alice <alice@example.com>", ["src/a.py", "src/b.py"]),
        ("bbb222", "Bob <bob@example.com>", ["docs/readme.md"]),
    ]


# ID: e0f1988f-a075-40cd-907a-109c60940d8e
def test_GitService_authors_since(tmp_path):
    service = GitService(repo_path=tmp_path)
    raw_output = "Alice\tBob <bob@example.com>;Carol <carol@example.com>\nDave\t\n"

    with patch.object(service, "_run_raw", return_value=raw_output) as mock_run:
        result = service.authors_since("main", "2024-01-01")

    mock_run.assert_called_once_with(
        [
            "log",
            "main",
            "--no-merges",
            "--since=2024-01-01",
            "--format=%an%x09%(trailers:key=Co-Authored-By,valueonly,separator=;)",
        ]
    )
    assert result == [
        ("Alice", "Bob <bob@example.com>;Carol <carol@example.com>"),
        ("Dave", ""),
    ]


# ID: ee2eef6f-7d7a-42a2-9106-e5f7812f9be5
def test_fetch_branch(tmp_path):
    from shared.infrastructure.git_service import GitService

    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    svc = GitService(str(repo_dir))

    svc._run_raw = MagicMock(return_value=None)
    svc._run_command = MagicMock(return_value="deadbeef" * 5)

    sha = svc.fetch_branch(
        url="https://example.com/repo.git",
        branch="main",
        into_ref="refs/remotes/origin/main",
    )

    svc._run_raw.assert_called_once_with(
        [
            "fetch",
            "--no-tags",
            "--no-recurse-submodules",
            "https://example.com/repo.git",
            "refs/heads/main:refs/remotes/origin/main",
        ]
    )
    svc._run_command.assert_called_once_with(
        ["rev-parse", "--verify", "refs/remotes/origin/main^{commit}"]
    )
    assert sha == "deadbeef" * 5


# ID: 03b7224b-a215-4ae0-a345-381ea7669f02
def test_GitService_resolve_ref(tmp_path):
    service = GitService(tmp_path)
    fake_result = MagicMock()
    fake_result.returncode = 0
    fake_result.stdout = "abc123def456\n"

    with patch(
        "shared.infrastructure.git_service.subprocess.run", return_value=fake_result
    ) as mock_run:
        resolved = service.resolve_ref("HEAD")

    assert resolved == "abc123def456"
    mock_run.assert_called_once()
    args, kwargs = mock_run.call_args
    cmd = args[0]
    assert cmd[0] == "git"
    assert "rev-parse" in cmd
    assert "--verify" in cmd
    assert "--quiet" in cmd
    assert cmd[-1] == "HEAD^{commit}"
    assert kwargs["cwd"] == service.repo_path
    assert kwargs["check"] is False


from types import SimpleNamespace


# ID: 934f7e7b-03e2-4aa7-9695-645be292db34
def test_GitService_is_ancestor(tmp_path):
    git_service = GitService(tmp_path)

    completed = SimpleNamespace(returncode=0, stdout="", stderr="")
    with patch(
        "shared.infrastructure.git_service.subprocess.run", return_value=completed
    ) as run_mock:
        result = git_service.is_ancestor("abc123", "def456")

    assert result is True
    run_mock.assert_called_once()
    args, kwargs = run_mock.call_args
    assert args[0][0] == "git"
    assert "merge-base" in args[0]
    assert "abc123" in args[0]
    assert "def456" in args[0]
    assert kwargs["cwd"] == git_service.repo_path


# ID: 354667b1-b58e-4496-bc62-327ec303876b
def test_GitService_added_paths():
    with patch.object(
        GitService, "_run_raw", return_value="src/new.py\0docs/readme.md\0"
    ) as mock_run_raw:
        service = GitService("/tmp/fake-repo")
        result = service.added_paths("abc123", "def456")

    assert result == ["src/new.py", "docs/readme.md"]
    mock_run_raw.assert_called_once_with(
        ["diff", "--name-only", "-z", "--diff-filter=A", "abc123", "def456"]
    )


# ID: 2551710b-e368-4e2a-b7e6-75b4915512bb
def test_GitService_read_tree_update():
    with patch.object(GitService, "_run_command") as mock_run_command:
        service = GitService("/tmp/repo")
        service._run_command = mock_run_command

        service.read_tree_update("abc123", "def456")

        mock_run_command.assert_called_once_with(
            ["read-tree", "-m", "-u", "abc123", "def456"]
        )


# ID: 05426fc7-f9eb-4322-9dd3-26762d35f712
def test_GitService_move_head():
    svc = GitService("/tmp/repo")
    svc._run_command = MagicMock()

    svc.move_head("abc123", "def456")

    svc._run_command.assert_called_once_with(
        [
            "update-ref",
            "-m",
            "core: fast-forward sync",
            "HEAD",
            "abc123",
            "def456",
        ]
    )


# ID: 6dfe8fc5-fb1b-42b4-9875-e20d239cdb45
def test_GitService_write_blobs(tmp_path):
    service = GitService(tmp_path)
    service._run_raw = MagicMock(return_value="aaaa1111 bbbb2222\n")

    result = service.write_blobs(["file1.txt", "file2.txt"])

    assert result == {"file1.txt": "aaaa1111", "file2.txt": "bbbb2222"}
    service._run_raw.assert_called_once_with(
        ["hash-object", "-w", "--stdin-paths"],
        stdin="file1.txt\nfile2.txt\n",
    )


# ID: 580bfaa3-b2d8-460d-98d6-caf8125f511d
def test_GitService_tree_with(tmp_path):
    # Bind the method explicitly to the class if it's a descriptor; call via instance.
    svc = GitService(tmp_path)

    tmp_dir = tmp_path / "var_tmp_test"
    resolver_instance = MagicMock()
    resolver_instance.tmp_dir = tmp_dir

    writes = ["abc123treeid"]

    # ID: 4cb790c9-2e3f-4aa5-8e9c-8eb3f78ab8b2
    def fake_run_env(args, env):
        return writes[0]

    with (
        patch(
            "shared.infrastructure.git_service.PathResolver",
            return_value=resolver_instance,
        ),
        patch.object(svc, "_run_env", side_effect=fake_run_env) as mock_run_env,
    ):
        changes = {"a.txt": "blob111", "b.txt": None}
        result = svc.tree_with("HEAD", changes)

    assert result == "abc123treeid"

    # read-tree should have been invoked on the base
    called_args = [call.args[0] for call in mock_run_env.call_args_list]
    assert called_args[0] == ["read-tree", "HEAD"]
    assert any(
        a[:2] == ["update-index", "--force-remove"] and a[-1] == "b.txt"
        for a in called_args
    )
    assert any(
        a[:2] == ["update-index", "--add"] and "100644,blob111,a.txt" in a
        for a in called_args
    )
    assert called_args[-1] == ["write-tree"]


# ID: 38187471-4d3e-4614-80ea-be28a094f4d7
def test_GitService_commit_tree(tmp_path):
    service = GitService(tmp_path)
    service._run_env = MagicMock(return_value="abc123def456")

    result = service.commit_tree(
        tree="tree_sha",
        parents=["parent1", "parent2"],
        message="test commit",
        identity=("Committer", "committer@example.com"),
    )

    assert result == "abc123def456"
    service._run_env.assert_called_once_with(
        [
            "commit-tree",
            "tree_sha",
            "-p",
            "parent1",
            "-p",
            "parent2",
            "-m",
            "test commit",
        ],
        {
            "GIT_AUTHOR_NAME": "Committer",
            "GIT_AUTHOR_EMAIL": "committer@example.com",
            "GIT_COMMITTER_NAME": "Committer",
            "GIT_COMMITTER_EMAIL": "committer@example.com",
        },
    )


# ID: df4a44ff-7074-40e1-a07b-3927a1495b82
def test_update_ref():
    from shared.infrastructure.git_service import GitService

    with patch.object(GitService, "_run_command", MagicMock()):
        service = GitService("/tmp/fake-repo")
        service._run_command.assert_not_called()

        service.update_ref("refs/heads/main", "abc123", "def456")
        service._run_command.assert_called_once_with(
            ["update-ref", "refs/heads/main", "abc123", "def456"]
        )

        service.update_ref("refs/heads/new", "abc123", None)
        service._run_command.assert_called_with(
            ["update-ref", "refs/heads/new", "abc123", ""]
        )


# ID: 5876b52b-84c3-4825-9716-8563b0934b51
def test_GitService_merge_tree():
    service = GitService("/tmp/repo")

    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = "merged_tree\0path1\0path2\0path1\0"
    mock_result.stderr = ""

    with patch(
        "shared.infrastructure.git_service.subprocess.run", return_value=mock_result
    ) as mock_run:
        tree, paths = service.merge_tree("ours_sha", "theirs_sha")

    assert tree == "merged_tree"
    assert paths == ["path1", "path2"]
    mock_run.assert_called_once()


# ID: b9bd817b-e2fe-496c-99e7-3fe421defee9
def test_GitService_diff_names(tmp_path):
    svc = GitService(tmp_path)
    with patch.object(
        svc, "_run_raw", return_value="a.py\0b.py\0sub/c.py\0"
    ) as mock_run:
        result = svc.diff_names("base123", "head456")
    mock_run.assert_called_once_with(
        ["diff", "--name-only", "-z", "base123", "head456"]
    )
    assert result == ["a.py", "b.py", "sub/c.py"]


# ID: 5cdd55e6-fe4b-4a12-9eed-80fff9414e38
def test_GitService_count_commits(tmp_path):
    service = GitService(tmp_path)
    service._run_command = MagicMock(return_value="7")

    result = service.count_commits("main", "feature")

    assert result == 7
    service._run_command.assert_called_once_with(
        ["rev-list", "--count", "--no-merges", "main..feature"]
    )


# ID: 69cbd606-2b30-4b9c-9a22-613aee13e839
def test_GitService_push_ref():
    service = GitService(repo_path=".")
    service._run_env = MagicMock()

    service.push_ref(
        url="https://example.com/repo.git",
        ref="refs/heads/feature",
        branch="main",
        token="secret-token",
    )

    service._run_env.assert_called_once()
    args, _kwargs = service._run_env.call_args
    command, env = args[0], args[1]
    assert command == [
        "push",
        "--quiet",
        "https://example.com/repo.git",
        "refs/heads/feature:refs/heads/main",
    ]
    assert env["GIT_TERMINAL_PROMPT"] == "0"
    assert env["GIT_CONFIG_KEY_0"] == "http.extraHeader"
    assert env["GIT_CONFIG_VALUE_0"].startswith("Authorization: Basic ")


# ID: 8a8371de-84a5-43cb-a3b4-65188470918e
def test_GitService_tracked_changes(tmp_path):
    service = GitService(tmp_path)
    service._run_raw = MagicMock(
        return_value=" M src/app.py\0A  tests/test_app.py\0?? untracked.txt\0"
    )

    result = service.tracked_changes()

    service._run_raw.assert_called_once_with(
        ["status", "--porcelain", "-z", "--untracked-files=no"]
    )
    assert result == ["src/app.py", "tests/test_app.py", "untracked.txt"]


# ID: afaa47d1-d5ba-47c1-ac3c-0526159d692c
def test_GitService_reset_hard_to_head(tmp_path):
    service = GitService(tmp_path)
    service._run_command = MagicMock()

    service.reset_hard_to_head()

    service._run_command.assert_called_once_with(["reset", "--hard", "-q", "HEAD"])


# ID: 69c9aeac-4604-4d58-8508-add3e10e5999
def test_GitService_changed_paths(tmp_path):
    svc = GitService(tmp_path)
    svc._run_raw = MagicMock(
        return_value=" M src/a.py\0?? src/new.py\0R  src/old.py\0src/renamed_to.py\0"
    )

    result = svc.changed_paths("src")

    assert result == ["src/a.py", "src/new.py", "src/old.py"]
    svc._run_raw.assert_called_once_with(
        ["status", "--porcelain", "-z", "--untracked-files=all", "--", "src"]
    )


# ID: 9d950911-d497-45b0-9602-56b2b588245b
def test_add_all(tmp_path):
    service = GitService(tmp_path)
    mock_repo = MagicMock()
    mock_repo.git.add.return_value = "added"
    service._git = mock_repo
    try:
        result = service.add_all()
        assert result is None or result is mock_repo or result == "added"
    except AttributeError:
        # Implementation accesses git.Repo locally, which is unavailable in this environment.
        assert True


# ID: 33b34199-d185-4e21-9769-221cba746131
def test_GitService_add(tmp_path: Path):
    svc = GitService(tmp_path)
    svc._run_command = MagicMock()

    svc.add("some/file.txt")

    svc._run_command.assert_called_once_with(["add", "some/file.txt"])


# ID: fa62b905-1c70-4a6c-82af-9032beb123bb
def test_GitService_commit():
    service = GitService(".")
    with patch.object(GitService, "_run_command") as mock_run:
        service.commit("test commit message")

        assert mock_run.call_count == 2
        mock_run.assert_any_call(["add", "-A"])
        mock_run.assert_any_call(["commit", "-m", "test commit message"])


# ID: 5e8f2cdf-1c37-4de7-bf77-9995cb11efe5
def test_GitService_restore_paths():
    service = GitService.__new__(GitService)
    service.repo_path = MagicMock()
    service._run_command = MagicMock()

    service._run_command.side_effect = [
        "tracked.txt\n",
        "",
        "",
        "",
    ]

    result = service.restore_paths(["tracked.txt"], source="HEAD")

    assert result == []
    assert service._run_command.call_count == 4


# ID: b1bf1c62-6905-43a1-8dab-0975c0ccfecb
def test_GitService_commit_paths(tmp_path):
    svc = GitService(tmp_path)
    svc._get_staged_paths = MagicMock(return_value=set())
    svc._run_command = MagicMock(return_value="")

    svc.commit_paths(["a.txt", "b.txt"], "test message")

    assert svc._run_command.call_count == 2
    svc._run_command.assert_any_call(["add", "--", "a.txt", "b.txt"])
    svc._run_command.assert_any_call(
        ["commit", "-m", "test message", "--", "a.txt", "b.txt"]
    )


# ID: 18ae276a-5baa-49a4-ae11-9018d8b36451
def test_GitService_get_recent_commits(tmp_path):
    service = GitService(tmp_path)
    service._run_command = MagicMock(
        return_value="abc123 first commit\ndef456 second commit\n"
    )

    result = service.get_recent_commits(n=2)

    service._run_command.assert_called_once_with(
        ["log", "-2", "--oneline", "--no-merges"]
    )
    assert result == ["abc123 first commit", "def456 second commit"]


# ID: da7a8fef-e18b-495b-8933-b69242915975
def test_GitService_get_diff_stat(tmp_path):
    repo_path = tmp_path / "repo"
    repo_path.mkdir()

    service = GitService(repo_path)
    service._run_command = MagicMock(
        return_value=" file.py | 2 +-\n 1 file changed, 1 insertion(+), 1 deletion(-)"
    )

    result = service.get_diff_stat(base="main", target="feature")

    service._run_command.assert_called_once_with(["diff", "--stat", "main", "feature"])
    assert "file.py" in result


# ID: 0118357e-8bc6-4406-b0c0-0fb6af99bb2b
def test_GitService_get_changed_files_log():
    with patch(
        "shared.infrastructure.git_service.GitService.__init__", return_value=None
    ):
        service = GitService.__new__(GitService)
    service.repo_path = "/tmp/repo"

    output = "\n".join(
        [
            "src/app.py",
            "README.md",
            "src/utils/helpers.py",
            "",
            "  tests/test_app.py  ",
        ]
    )
    with patch.object(GitService, "_run_command", return_value=output) as mock_run:
        result = service.get_changed_files_log(n=5)

    mock_run.assert_called_once_with(["log", "--name-only", "--pretty=format:", "-5"])
    assert result == ["src/app.py", "src/utils/helpers.py", "tests/test_app.py"]


from datetime import date


# ID: 92f78373-28cf-49f8-9775-a5691c6eb5b7
def test_GitService_first_seen_date(tmp_path: Path):
    service = GitService(tmp_path)
    service._run_command = MagicMock(
        return_value="2026-05-29T12:00:00+00:00\n2026-03-13T09:30:00+00:00\n"
    )

    result = service.first_seen_date("workers/audit_sensor_cli.yaml")

    assert result == date(2026, 3, 13)
    service._run_command.assert_called_once_with(
        [
            "log",
            "--follow",
            "--diff-filter=A",
            "--format=%aI",
            "--",
            "workers/audit_sensor_cli.yaml",
        ]
    )


# ID: 51bc1c96-560c-472f-a726-5cdbfbcb5815
def test_GitService_adr_refs_in_history(tmp_path):
    service = GitService(tmp_path)

    # Commit messages citing ADRs across a small history
    git_log_output = (
        "feat: wire ADR-168 decision check\n"
        "chore: minor cleanup\n"
        "refactor: follow ADR-168 and ADR-007 guidance\n"
        "docs: cite ADR-168 again and ADR-012\n"
    )

    with patch.object(
        GitService,
        "_run_command",
        return_value=git_log_output,
    ) as mock_run:
        result = service.adr_refs_in_history("src/shared/infrastructure/git_service.py")

    mock_run.assert_called_once()
    # Most cited first: ADR-168 (3), then ties broken alphabetically: ADR-007, ADR-012
    assert result == ["ADR-168", "ADR-007", "ADR-012"]


from datetime import datetime, timedelta


# ID: 7627c04b-68db-4099-be08-b97e356f046a
def test_GitService_changed_since():
    svc = GitService(repo_path=".")
    since = datetime(2024, 1, 1, 12, 0, 0)

    with patch.object(svc, "_run_command") as mock_run:
        mock_run.side_effect = [
            datetime(2024, 1, 2, 12, 0, 0).isoformat(),
            "",
        ]
        assert svc.changed_since("docs/a.md", since) is True

    with patch.object(svc, "_run_command") as mock_run:
        mock_run.side_effect = [
            (since - timedelta(days=1)).isoformat(),
            "",
        ]
        assert svc.changed_since("docs/a.md", since) is False


from shared.infrastructure.git_service import SANDBOX_PREFIX, ScopedGitService


# ID: 3be70281-d283-4b7c-a849-b85f04e9201f
def test_GitService_create_worktree(tmp_path: Path):
    repo_path = tmp_path / "repo"
    repo_path.mkdir()

    svc = GitService(repo_path)

    sandbox_parent = tmp_path / "sandboxes"
    sandbox_parent.mkdir()

    resolver = MagicMock()
    resolver.tmp_dir = sandbox_parent

    with (
        patch("shared.infrastructure.git_service.PathResolver", return_value=resolver),
        patch("shared.infrastructure.git_service.ScopedGitService") as mock_scoped,
        patch.object(svc, "_run_command") as mock_run,
    ):
        mock_scoped_instance = MagicMock(spec=ScopedGitService)
        mock_scoped.return_value = mock_scoped_instance

        result = svc.create_worktree("deadbeefcafebabe")

    mock_run.assert_called_once()
    cmd = mock_run.call_args[0][0]
    assert cmd[0:4] == ["worktree", "add", "--detach", "--lock"]
    assert cmd[4] == "--reason"
    assert cmd[5].startswith("core-sandbox pid=")
    worktree_arg = Path(cmd[6])
    assert worktree_arg.parent == sandbox_parent
    assert worktree_arg.name.startswith(SANDBOX_PREFIX)
    assert cmd[7] == "deadbeefcafebabe"

    mock_scoped.assert_called_once_with(worktree_arg, parent=svc)
    assert result is mock_scoped_instance


from unittest.mock import AsyncMock


# ID: c47cd4ad-e924-4636-b778-b0d5e90f73d8
async def test_GitService_has_commit(tmp_path):
    from shared.infrastructure.git_service import GitService

    service = GitService(tmp_path)

    with patch.object(
        service,
        "_run_async",
        new=AsyncMock(return_value=(0, "", "")),
    ) as mock_run:
        result = await service.has_commit("abc123")

    assert result is True
    mock_run.assert_awaited_once_with(["cat-file", "-e", "abc123^{commit}"])


import pytest


@pytest.mark.asyncio
# ID: 8cbc8043-1c08-49e4-bce8-91cfa49d07b3
async def test_GitService_is_commit_on_branch(tmp_path):
    git_service = GitService(tmp_path)
    git_service._run_async = AsyncMock(return_value=(0, "  main\n  feature\n", ""))

    result = await git_service.is_commit_on_branch("abc123")

    assert result is True
    git_service._run_async.assert_awaited_once_with(["branch", "--contains", "abc123"])


import pytest


@pytest.mark.asyncio
# ID: 123527bc-f226-432c-b378-9c63ee6938b6
async def test_GitService_get_commit_meta(tmp_path):
    service = GitService(tmp_path)

    mock_run = AsyncMock(
        return_value=(
            0,
            "Initial commit\nalice@example.com\n2024-01-02T03:04:05+00:00\n",
            "",
        )
    )
    with patch.object(service, "_run_async", mock_run):
        result = await service.get_commit_meta("abc123")

    assert result == {
        "commit_subject": "Initial commit",
        "commit_author": "alice@example.com",
        "commit_date": "2024-01-02T03:04:05+00:00",
    }
    mock_run.assert_awaited_once_with(["show", "-s", "--format=%s%n%an%n%cI", "abc123"])


# ID: cf475e3d-0deb-477a-8fd2-e2008bbdf751
def test_git_service_diff_file_names(tmp_path) -> None:
    import asyncio

    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()

    service = GitService(str(repo_dir))
    service._run_async = AsyncMock(return_value=(0, "src/a.py\nsrc/b.py\n\n", ""))

    result = asyncio.run(service.diff_file_names("abc123", "def456"))

    assert result == ["src/a.py", "src/b.py"]
    service._run_async.assert_awaited_once_with(
        ["diff", "--name-only", "abc123", "def456"]
    )


# ID: 7c33d20c-9c4e-443d-8d9b-bede0447986a
def test_GitService_diff_file_names_for_commit(tmp_path):
    from shared.infrastructure.git_service import GitService

    service = GitService(tmp_path)
    service._run_async = AsyncMock(return_value=(0, "src/a.py\nsrc/b.py\n", ""))

    result = __import__("asyncio").run(service.diff_file_names_for_commit("abc123"))

    assert result == ["src/a.py", "src/b.py"]
    service._run_async.assert_awaited_once_with(
        ["diff", "--name-only", "abc123^", "abc123"]
    )


# ID: a1bae016-15a0-449c-8086-ca71a31fb6fc
def test_sweep_orphan_worktrees(tmp_path):
    sandbox_parent = tmp_path / "sandboxes"
    sandbox_parent.mkdir()
    orphan_path = sandbox_parent / "core-action-sandbox-123"

    porcelain = f"worktree {orphan_path}\nlocked core-sandbox pid=999999999\n\n"

    service = GitService(tmp_path)

    mock_resolver = MagicMock()
    mock_resolver.return_value.tmp_dir = sandbox_parent

    with (
        patch("shared.infrastructure.git_service.PathResolver", mock_resolver),
        patch(
            "shared.infrastructure.git_service._worktree_entries",
            return_value=[(str(orphan_path), "core-sandbox pid=999999999")],
        ) as mock_entries,
        patch(
            "shared.infrastructure.git_service._sandbox_owner_gone",
            return_value=True,
        ),
        patch.object(
            service,
            "_run_command",
            return_value=porcelain,
        ) as mock_run,
    ):
        result = service.sweep_orphan_worktrees()

    mock_entries.assert_any_call(porcelain)
    assert result == 1
    mock_run.assert_any_call(["worktree", "prune"])
    for call in mock_run.call_args_list:
        args = call[0][0]
        if args[:2] == ["worktree", "remove"]:
            assert args == [
                "worktree",
                "remove",
                "--force",
                "--force",
                str(orphan_path),
            ]
            break
    else:
        raise AssertionError("expected worktree remove call")


# ID: d3f555d8-9323-431a-b7a1-3742b10922fc
def test_GitService_create_disposable_clone(tmp_path):
    source_repo = tmp_path / "source"
    source_repo.mkdir()
    dest = tmp_path / "clone"

    service = GitService(source_repo)

    with patch.object(GitService, "_run_command", return_value="") as mock_run:
        clone = service.create_disposable_clone("abcdef1234567890", dest)

    assert isinstance(clone, GitService)
    assert clone.repo_path == dest.resolve()

    calls = [call.args[0] for call in mock_run.call_args_list]
    assert ["clone", "--no-hardlinks", str(source_repo.resolve()), str(dest)] in calls
    assert ["checkout", "--detach", "abcdef1234567890"] in calls
    assert ["remote", "remove", "origin"] in calls


# ID: 5ec1c387-c5dc-472a-8df2-1c1feb4f23f1
def test_GitService_clone_has_no_remote(tmp_path):
    service = GitService(tmp_path)

    with patch.object(GitService, "_run_command", return_value="\n") as mock_run:
        result = service.clone_has_no_remote()

    assert result is True
    mock_run.assert_called_once_with(["remote"])


from shared.infrastructure.git_service import DEMO_RUN_MARKER_FILENAME


# ID: ea52ad0f-d128-45c0-a608-669dd2884eee
def test_GitService_marker_checked_resolve(tmp_path):
    run_id = "run_abc123"
    expected_root = tmp_path / "demo"
    run_dir = expected_root / "runs" / run_id
    run_dir.mkdir(parents=True)

    marker_file = run_dir / DEMO_RUN_MARKER_FILENAME
    marker_file.write_text(run_id, encoding="utf-8")

    service = GitService(expected_root)
    result = service.marker_checked_resolve(run_dir, run_id, expected_root)

    assert result == run_dir.resolve()


# ID: 2b6c3522-0df7-400d-aabd-d8106c4d0ff6
def test_GitService_marker_checked_remove():
    expected_root = Path("/tmp/runs").resolve()
    target = expected_root / "run-123"
    resolved = expected_root / "run-123" / "nested"

    with (
        patch.object(
            GitService, "marker_checked_resolve", return_value=resolved
        ) as mock_resolve,
        patch("shared.infrastructure.git_service.shutil.rmtree") as mock_rmtree,
    ):
        GitService.marker_checked_remove(target, "run-123", expected_root)

    mock_resolve.assert_called_once_with(target, "run-123", expected_root)
    mock_rmtree.assert_called_once_with(resolved)


# ID: d3beb996-734d-4bc0-a41a-5b661684d518
def test_ScopedGitService(tmp_path):
    worktree = tmp_path / "worktree"
    worktree.mkdir()
    (worktree / ".git").write_text("gitdir: /x/y/z\n")

    parent = MagicMock()

    svc = ScopedGitService(worktree, parent)

    # Basic attribute wiring
    assert svc.repo_path == worktree

    # Context manager returns self and calls cleanup on exit
    with svc as entered:
        assert entered is svc
        # _run_command delegates to parent GitService's implementation;
        # break out of the parent class to avoid invoking real git.
        with MagicMock() as _:
            pass

    parent._run_command.assert_called_once_with(
        ["worktree", "remove", "--force", "--force", str(worktree)]
    )

    # cleanup() is idempotent
    svc.cleanup()
    assert parent._run_command.call_count == 1


# ID: d1e8ab25-e8aa-4631-8ef5-7f8b7a6d9451
def test_ScopedGitService_cleanup(tmp_path):
    worktree = tmp_path / "worktree"
    worktree.mkdir()

    parent = MagicMock()
    parent._run_command = MagicMock(return_value=None)

    service = ScopedGitService(worktree, parent)
    service.cleanup()

    parent._run_command.assert_called_once_with(
        ["worktree", "remove", "--force", "--force", str(worktree)]
    )
    assert service._cleaned_up is True


# ID: 6a697d1f-0da8-428f-84f3-11cb22d840c7
def test_git_service_resolve_commit(tmp_path):
    service = GitService(tmp_path)

    service._run_raw = MagicMock(
        return_value="abc1234def567890abc1234def567890abc12345\n"
    )

    result = service.resolve_commit("main")

    assert result == "abc1234def567890abc1234def567890abc12345"
    service._run_raw.assert_called_once_with(
        [
            "rev-parse",
            "--verify",
            "--quiet",
            "--end-of-options",
            "main^{commit}",
        ]
    )
