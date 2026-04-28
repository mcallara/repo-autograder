from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path
import subprocess


REFERENCE_REPO_URL = "https://github.com/mcallara/my-project"

MAIN_BRANCH = "main"
FEATURE_BRANCH = "feature"
REFERENCE_COMMIT_MESSAGES = {
    "main": [
        "Create file1.txt with the first line",
        "Add second line to file1.txt",
        "Add third line to file1.txt",
    ],
    "feature": [
        "Add file2.txt and modify file1.txt",
        "Add fifth and sixth lines to file1.txt",
    ],
}
MAIN_FILE1 = "\n".join(
    [
        "This is the first line.",
        "This is the second line.",
        "This is the third line.",
    ]
)
FEATURE_FILE1 = "\n".join(
    [
        "This is the first line.",
        "This is the second line.",
        "This is the third line.",
        "This is the fourth line.",
        "This is the fifth line.",
        "This is the sixth line.",
    ]
)
FEATURE_FILE2 = "This is the first line."


class GitCommandError(RuntimeError):
    """Raised when a git command cannot be executed successfully."""


@dataclass(slots=True)
class CheckResult:
    key: str
    title: str
    passed: bool
    details: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(slots=True)
class GradeReport:
    repository: str
    reference_repo: str
    checks: list[CheckResult]

    @property
    def passed(self) -> bool:
        return all(check.passed for check in self.checks)

    @property
    def passed_checks(self) -> int:
        return sum(1 for check in self.checks if check.passed)

    @property
    def total_checks(self) -> int:
        return len(self.checks)

    @property
    def score_percent(self) -> float:
        if not self.checks:
            return 0.0
        return round((self.passed_checks / self.total_checks) * 100, 1)

    def to_dict(self) -> dict[str, object]:
        return {
            "repository": self.repository,
            "reference_repo": self.reference_repo,
            "passed": self.passed,
            "passed_checks": self.passed_checks,
            "total_checks": self.total_checks,
            "score_percent": self.score_percent,
            "checks": [check.to_dict() for check in self.checks],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)

    def to_text(self) -> str:
        lines = [
            f"Repository: {self.repository}",
            f"Reference:  {self.reference_repo}",
            "",
        ]
        for check in self.checks:
            status = "PASS" if check.passed else "FAIL"
            lines.append(f"[{status}] {check.title}")
            lines.append(f"       {check.details}")
        lines.append("")
        lines.append(
            f"Score: {self.passed_checks}/{self.total_checks} ({self.score_percent:.1f}%)"
        )
        lines.append("Result: PASS" if self.passed else "Result: FAIL")
        return "\n".join(lines)


def grade_repository(
    repo_path: str | Path,
    *,
    remote_name: str = "origin",
    require_remote: bool = True,
    strict_messages: bool = False,
) -> GradeReport:
    repo = Path(repo_path).resolve()
    checks: list[CheckResult] = []

    is_git_repo, repo_details = _is_git_repo(repo)
    checks.append(
        CheckResult(
            key="git_repo",
            title="Repository is a git repository",
            passed=is_git_repo,
            details=repo_details,
        )
    )
    if not is_git_repo:
        return GradeReport(str(repo), REFERENCE_REPO_URL, checks)

    main_ref = _resolve_branch_ref(repo, MAIN_BRANCH, remote_name)
    feature_ref = _resolve_branch_ref(repo, FEATURE_BRANCH, remote_name)

    checks.append(
        CheckResult(
            key="main_branch",
            title="Main branch exists",
            passed=main_ref is not None,
            details=_branch_detail(MAIN_BRANCH, main_ref, remote_name),
        )
    )
    checks.append(
        CheckResult(
            key="feature_branch",
            title="Feature branch exists",
            passed=feature_ref is not None,
            details=_branch_detail(FEATURE_BRANCH, feature_ref, remote_name),
        )
    )

    if main_ref is None or feature_ref is None:
        if require_remote:
            checks.append(
                CheckResult(
                    key="remote_push",
                    title=f"Required branches are pushed to remote '{remote_name}'",
                    passed=False,
                    details="Branch resolution failed before the remote check could run.",
                )
            )
        return GradeReport(str(repo), REFERENCE_REPO_URL, checks)

    merge_base = _run_git(repo, ["merge-base", main_ref, feature_ref]).strip()
    main_sha = _run_git(repo, ["rev-parse", main_ref]).strip()
    main_is_ancestor = merge_base == main_sha
    checks.append(
        CheckResult(
            key="branch_shape",
            title="Feature branch includes the tip of main",
            passed=main_is_ancestor,
            details=(
                f"merge-base(main, feature) is {merge_base[:7]}; "
                f"main tip is {main_sha[:7]}."
            ),
        )
    )

    checks.append(
        CheckResult(
            key="main_file1",
            title="main has the expected three-line file1.txt",
            passed=_normalize_text(_show_file(repo, main_ref, "file1.txt"))
            == MAIN_FILE1,
            details=_describe_file(repo, main_ref, "file1.txt", MAIN_FILE1),
        )
    )
    checks.append(
        CheckResult(
            key="main_no_file2",
            title="main does not contain file2.txt",
            passed=_show_file(repo, main_ref, "file2.txt") is None,
            details=_file_presence_detail(repo, main_ref, "file2.txt", should_exist=False),
        )
    )
    checks.append(
        CheckResult(
            key="feature_file1",
            title="feature has the expected six-line file1.txt",
            passed=_normalize_text(_show_file(repo, feature_ref, "file1.txt"))
            == FEATURE_FILE1,
            details=_describe_file(repo, feature_ref, "file1.txt", FEATURE_FILE1),
        )
    )
    checks.append(
        CheckResult(
            key="feature_file2",
            title="feature contains file2.txt with the expected contents",
            passed=_normalize_text(_show_file(repo, feature_ref, "file2.txt"))
            == FEATURE_FILE2,
            details=_describe_file(repo, feature_ref, "file2.txt", FEATURE_FILE2),
        )
    )

    checks.extend(_check_commit_structure(repo, main_ref, feature_ref, merge_base))

    if strict_messages:
        checks.extend(_check_commit_messages(repo, main_ref, feature_ref, merge_base))

    if require_remote:
        remote_passed, remote_details = _check_remote_heads(
            repo, remote_name, main_ref, feature_ref
        )
        checks.append(
            CheckResult(
                key="remote_push",
                title=f"Required branches are pushed to remote '{remote_name}'",
                passed=remote_passed,
                details=remote_details,
            )
        )

    return GradeReport(str(repo), REFERENCE_REPO_URL, checks)


def _check_commit_structure(
    repo: Path, main_ref: str, feature_ref: str, merge_base: str
) -> list[CheckResult]:
    main_commits = _rev_list(repo, main_ref)
    feature_commits = _rev_list(repo, f"{merge_base}..{feature_ref}")

    main_sequence = _find_expected_sequence(
        repo,
        main_commits,
        [
            {"file1.txt": MAIN_FILE1.splitlines()[:1]},
            {"file1.txt": MAIN_FILE1.splitlines()[:2]},
            {"file1.txt": MAIN_FILE1.splitlines()[:3]},
        ],
    )
    feature_sequence = _find_expected_sequence(
        repo,
        feature_commits,
        [
            {
                "file1.txt": FEATURE_FILE1.splitlines()[:4],
                "file2.txt": FEATURE_FILE2.splitlines(),
            },
            {
                "file1.txt": FEATURE_FILE1.splitlines()[:6],
                "file2.txt": FEATURE_FILE2.splitlines(),
            },
        ],
    )

    results = [
        CheckResult(
            key="main_commit_sequence",
            title="main contains three incremental commits that build file1.txt",
            passed=main_sequence is not None,
            details=(
                "Found commits "
                + ", ".join(commit[:7] for commit in main_sequence)
                if main_sequence
                else "Could not find three commits on main that produce 1, 2, and 3 lines in file1.txt."
            ),
        ),
        CheckResult(
            key="feature_commit_sequence",
            title="feature contains two incremental commits after branching",
            passed=feature_sequence is not None,
            details=(
                "Found commits "
                + ", ".join(commit[:7] for commit in feature_sequence)
                if feature_sequence
                else "Could not find the expected 4-line and 6-line milestones on feature."
            ),
        ),
    ]
    return results


def _check_commit_messages(
    repo: Path, main_ref: str, feature_ref: str, merge_base: str
) -> list[CheckResult]:
    main_subjects = _run_git(repo, ["log", "--reverse", "--format=%s", main_ref]).splitlines()
    feature_subjects = _run_git(
        repo, ["log", "--reverse", "--format=%s", f"{merge_base}..{feature_ref}"]
    ).splitlines()

    return [
        CheckResult(
            key="main_commit_messages",
            title="main uses the reference commit messages",
            passed=_contains_ordered_subsequence(
                main_subjects, REFERENCE_COMMIT_MESSAGES["main"]
            ),
            details=(
                "Found the reference message sequence on main."
                if _contains_ordered_subsequence(
                    main_subjects, REFERENCE_COMMIT_MESSAGES["main"]
                )
                else "Did not find the required main commit message sequence."
            ),
        ),
        CheckResult(
            key="feature_commit_messages",
            title="feature uses the reference commit messages",
            passed=_contains_ordered_subsequence(
                feature_subjects, REFERENCE_COMMIT_MESSAGES["feature"]
            ),
            details=(
                "Found the reference message sequence on feature."
                if _contains_ordered_subsequence(
                    feature_subjects, REFERENCE_COMMIT_MESSAGES["feature"]
                )
                else "Did not find the required feature commit message sequence."
            ),
        ),
    ]


def _check_remote_heads(
    repo: Path, remote_name: str, main_ref: str, feature_ref: str
) -> tuple[bool, str]:
    remote_exists = _run_git_optional(repo, ["remote", "get-url", remote_name])
    if remote_exists is None:
        return False, f"Remote '{remote_name}' is not configured."

    ls_remote = _run_git_optional(
        repo, ["ls-remote", "--heads", remote_name, MAIN_BRANCH, FEATURE_BRANCH]
    )
    if ls_remote is not None:
        seen = {
            line.split()[1].removeprefix("refs/heads/"): line.split()[0]
            for line in ls_remote.splitlines()
            if line.strip()
        }
        missing = [branch for branch in (MAIN_BRANCH, FEATURE_BRANCH) if branch not in seen]
        if missing:
            return False, f"Remote '{remote_name}' is missing branches: {', '.join(missing)}."
        return True, (
            f"Remote '{remote_name}' exposes main={seen[MAIN_BRANCH][:7]} "
            f"and feature={seen[FEATURE_BRANCH][:7]}."
        )

    main_remote_ref = f"refs/remotes/{remote_name}/{MAIN_BRANCH}"
    feature_remote_ref = f"refs/remotes/{remote_name}/{FEATURE_BRANCH}"
    if _ref_exists(repo, main_remote_ref) and _ref_exists(repo, feature_remote_ref):
        main_remote_sha = _run_git(repo, ["rev-parse", main_remote_ref]).strip()
        feature_remote_sha = _run_git(repo, ["rev-parse", feature_remote_ref]).strip()
        main_local_sha = _run_git(repo, ["rev-parse", main_ref]).strip()
        feature_local_sha = _run_git(repo, ["rev-parse", feature_ref]).strip()
        passed = main_remote_sha == main_local_sha and feature_remote_sha == feature_local_sha
        details = (
            f"Fell back to remote-tracking refs; {remote_name}/main={main_remote_sha[:7]}, "
            f"{remote_name}/feature={feature_remote_sha[:7]}."
        )
        if not passed:
            details += (
                f" Local refs differ: main={main_local_sha[:7]}, feature={feature_local_sha[:7]}."
            )
        return passed, details

    return False, (
        f"Could not query remote '{remote_name}' and no matching remote-tracking refs were found."
    )


def _find_expected_sequence(
    repo: Path,
    commits: list[str],
    milestones: list[dict[str, list[str]]],
) -> list[str] | None:
    if not commits:
        return None

    match: list[str] = []
    milestone_index = 0

    for commit in commits:
        expected_files = milestones[milestone_index]
        if _commit_matches(repo, commit, expected_files):
            match.append(commit)
            milestone_index += 1
        if milestone_index == len(milestones):
            return match

    return None


def _commit_matches(repo: Path, commit: str, expected_files: dict[str, list[str]]) -> bool:
    for filename, expected_lines in expected_files.items():
        content = _show_file(repo, commit, filename)
        normalized = _normalize_text(content)
        if normalized is None:
            return False
        if normalized.splitlines() != expected_lines:
            return False
    return True


def _contains_ordered_subsequence(items: list[str], expected: list[str]) -> bool:
    pointer = 0
    for item in items:
        if item == expected[pointer]:
            pointer += 1
            if pointer == len(expected):
                return True
    return False


def _describe_file(repo: Path, ref: str, filename: str, expected_text: str) -> str:
    content = _show_file(repo, ref, filename)
    if content is None:
        return f"{filename} is missing from {ref}."
    normalized = _normalize_text(content)
    actual_lines = len(normalized.splitlines())
    expected_lines = len(expected_text.splitlines())
    if normalized == expected_text:
        return f"{filename} matches the expected content ({actual_lines} lines)."
    return (
        f"{filename} differs on {ref}. Expected {expected_lines} lines but found "
        f"{actual_lines} lines."
    )


def _file_presence_detail(repo: Path, ref: str, filename: str, *, should_exist: bool) -> str:
    content = _show_file(repo, ref, filename)
    if should_exist:
        return f"{filename} exists on {ref}." if content is not None else f"{filename} is missing from {ref}."
    return (
        f"{filename} is absent from {ref}."
        if content is None
        else f"{filename} unexpectedly exists on {ref}."
    )


def _branch_detail(branch: str, ref: str | None, remote_name: str) -> str:
    if ref is None:
        return (
            f"Could not find '{branch}' under refs/heads/{branch} or "
            f"refs/remotes/{remote_name}/{branch}."
        )
    return f"Using {ref}."


def _resolve_branch_ref(repo: Path, branch: str, remote_name: str) -> str | None:
    remote_ref = f"refs/remotes/{remote_name}/{branch}"
    local_ref = f"refs/heads/{branch}"
    for ref in (local_ref, remote_ref):
        if _ref_exists(repo, ref):
            return ref
    return None


def _show_file(repo: Path, ref: str, filename: str) -> str | None:
    result = _run_git_optional(repo, ["show", f"{ref}:{filename}"])
    if result is None:
        return None
    return result


def _normalize_text(text: str | None) -> str | None:
    if text is None:
        return None
    return text.replace("\r\n", "\n").rstrip("\n")


def _ref_exists(repo: Path, ref: str) -> bool:
    completed = subprocess.run(
        ["git", "show-ref", "--verify", "--quiet", ref],
        cwd=repo,
        capture_output=True,
        text=True,
    )
    return completed.returncode == 0


def _rev_list(repo: Path, refspec: str) -> list[str]:
    output = _run_git(repo, ["rev-list", "--reverse", "--first-parent", refspec]).strip()
    if not output:
        return []
    return output.splitlines()


def _is_git_repo(repo: Path) -> tuple[bool, str]:
    if not repo.exists():
        return False, f"Path does not exist: {repo}"
    completed = subprocess.run(
        ["git", "rev-parse", "--is-inside-work-tree"],
        cwd=repo,
        capture_output=True,
        text=True,
    )
    if completed.returncode == 0 and completed.stdout.strip() == "true":
        return True, f"Found working tree at {repo}."

    completed = subprocess.run(
        ["git", "rev-parse", "--is-bare-repository"],
        cwd=repo,
        capture_output=True,
        text=True,
    )
    if completed.returncode == 0 and completed.stdout.strip() == "true":
        return True, f"Found bare repository at {repo}."

    return False, f"{repo} is not a git repository."


def _run_git(repo: Path, args: list[str]) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        message = completed.stderr.strip() or completed.stdout.strip() or "Unknown git error"
        raise GitCommandError(f"git {' '.join(args)} failed: {message}")
    return completed.stdout


def _run_git_optional(repo: Path, args: list[str]) -> str | None:
    completed = subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
    )
    if completed.returncode != 0:
        return None
    return completed.stdout
