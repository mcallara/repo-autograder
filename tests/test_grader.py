from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from repo_autograder.grader import grade_repository


DEFAULT_ENV = {
    "GIT_AUTHOR_NAME": "Student",
    "GIT_AUTHOR_EMAIL": "student@example.com",
    "GIT_COMMITTER_NAME": "Student",
    "GIT_COMMITTER_EMAIL": "student@example.com",
}

REFERENCE_MESSAGES = (
    "Create file1.txt with the first line",
    "Add second line to file1.txt",
    "Add third line to file1.txt",
    "Add file2.txt and modify file1.txt",
    "Add fifth and sixth lines to file1.txt",
)

ALT_MESSAGES = (
    "start file1",
    "line 2",
    "line 3",
    "feature work",
    "finish feature",
)


def run(cmd: list[str], cwd: Path, extra_env: dict[str, str] | None = None) -> str:
    env = os.environ.copy()
    env.update(DEFAULT_ENV)
    if extra_env:
        env.update(extra_env)
    completed = subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        text=True,
        capture_output=True,
        check=True,
    )
    return completed.stdout


def write(path: Path, lines: list[str]) -> None:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def create_reference_like_repo(
    root: Path,
    *,
    with_remote: bool,
    pushed_branches: tuple[str, ...] = ("main", "feature"),
    messages: tuple[str, ...] = REFERENCE_MESSAGES,
) -> Path:
    repo = root / "student-repo"
    repo.mkdir()
    run(["git", "init", "-b", "main"], cwd=repo)

    file1 = repo / "file1.txt"
    write(file1, ["This is the first line."])
    run(["git", "add", "file1.txt"], cwd=repo)
    run(["git", "commit", "-m", messages[0]], cwd=repo)

    write(file1, ["This is the first line.", "This is the second line."])
    run(["git", "add", "file1.txt"], cwd=repo)
    run(["git", "commit", "-m", messages[1]], cwd=repo)

    write(
        file1,
        [
            "This is the first line.",
            "This is the second line.",
            "This is the third line.",
        ],
    )
    run(["git", "add", "file1.txt"], cwd=repo)
    run(["git", "commit", "-m", messages[2]], cwd=repo)

    run(["git", "checkout", "-b", "feature"], cwd=repo)
    write(
        file1,
        [
            "This is the first line.",
            "This is the second line.",
            "This is the third line.",
            "This is the fourth line.",
        ],
    )
    write(repo / "file2.txt", ["This is the first line."])
    run(["git", "add", "file1.txt", "file2.txt"], cwd=repo)
    run(["git", "commit", "-m", messages[3]], cwd=repo)

    write(
        file1,
        [
            "This is the first line.",
            "This is the second line.",
            "This is the third line.",
            "This is the fourth line.",
            "This is the fifth line.",
            "This is the sixth line.",
        ],
    )
    run(["git", "add", "file1.txt"], cwd=repo)
    run(["git", "commit", "-m", messages[4]], cwd=repo)
    run(["git", "checkout", "main"], cwd=repo)

    if with_remote:
        remote = root / "origin.git"
        run(["git", "init", "--bare", str(remote)], cwd=root)
        run(["git", "remote", "add", "origin", str(remote)], cwd=repo)
        if pushed_branches:
            run(["git", "push", "-u", "origin", *pushed_branches], cwd=repo)

    return repo


@pytest.fixture
def repo_factory(tmp_path: Path):
    def _create(
        *,
        with_remote: bool,
        pushed_branches: tuple[str, ...] = ("main", "feature"),
        messages: tuple[str, ...] = REFERENCE_MESSAGES,
    ) -> Path:
        return create_reference_like_repo(
            tmp_path,
            with_remote=with_remote,
            pushed_branches=pushed_branches,
            messages=messages,
        )

    return _create


def test_grade_repository_passes_reference_like_repo(repo_factory) -> None:
    repo = repo_factory(with_remote=True)
    report = grade_repository(repo)

    assert report.passed is True
    assert report.score_percent == 100.0


def test_remote_check_fails_when_feature_was_not_pushed(repo_factory) -> None:
    repo = repo_factory(with_remote=True, pushed_branches=("main",))
    report = grade_repository(repo)

    remote_check = next(check for check in report.checks if check.key == "remote_push")
    assert report.passed is False
    assert remote_check.passed is False
    assert "feature" in remote_check.details


def test_skip_remote_check_allows_local_only_repo(repo_factory) -> None:
    repo = repo_factory(with_remote=False)
    report = grade_repository(repo, require_remote=False)

    assert report.passed is True


def test_strict_messages_are_optional(repo_factory) -> None:
    repo = repo_factory(with_remote=True, messages=ALT_MESSAGES)
    default_report = grade_repository(repo)
    strict_report = grade_repository(repo, strict_messages=True)

    message_checks = [
        check for check in strict_report.checks if check.key.endswith("commit_messages")
    ]

    assert default_report.passed is True
    assert strict_report.passed is False
    assert message_checks
    assert any(not check.passed for check in message_checks)


def test_cli_can_emit_json(repo_factory) -> None:
    repo = repo_factory(with_remote=False)
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "repo_autograder",
            str(repo),
            "--skip-remote-check",
            "--json",
        ],
        cwd=repo.parent,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["passed"] is True
