# repo-autograder

`repo-autograder` is a small Python CLI that checks whether a student repository has replicated the key git workflow from [`mcallara/my-project`](https://github.com/mcallara/my-project).

It focuses on the parts you mentioned for autograding:

- a `main` branch
- a `feature` branch
- separate commits instead of a single squashed change
- the expected file states on each branch
- a push to the remote for both branches

By default, the grader checks the git structure and file outcomes without forcing students to use the exact same commit messages. If you want that too, enable `--strict-messages`.

## What it checks

The default rubric verifies that:

- the target path is a git repository
- `main` exists
- `feature` exists
- `feature` includes the tip of `main`
- `main:file1.txt` contains exactly three lines
- `main` does not contain `file2.txt`
- `feature:file1.txt` contains exactly six lines
- `feature:file2.txt` exists and contains the expected text
- `main` contains three incremental milestones for `file1.txt`
- `feature` contains two incremental milestones after branching
- both branches exist on the configured remote unless `--skip-remote-check` is used

With `--strict-messages`, it also requires the reference commit messages:

- `Create file1.txt with the first line`
- `Add second line to file1.txt`
- `Add third line to file1.txt`
- `Add file2.txt and modify file1.txt`
- `Add fifth and sixth lines to file1.txt`

## Install

From this folder:

```bash
uv sync --dev
```

## Usage

Grade the current repository:

```bash
uv run repo-autograder
```

Grade a specific repository:

```bash
uv run repo-autograder /path/to/student-repo
```

Skip the remote push check:

```bash
uv run repo-autograder /path/to/student-repo --skip-remote-check
```

Require the exact reference commit messages:

```bash
uv run repo-autograder /path/to/student-repo --strict-messages
```

Emit JSON for CI or LMS ingestion:

```bash
uv run repo-autograder /path/to/student-repo --json
```

Use a different remote name:

```bash
uv run repo-autograder /path/to/student-repo --remote upstream
```

## Exit codes

- `0`: all checks passed
- `1`: the repository was graded, but one or more checks failed
- `2`: usage or git execution error

## Run tests

```bash
uv run pytest
```

## Assumptions

This grader is intentionally aimed at the git exercise represented by `mcallara/my-project`, not at general repository similarity. It checks the branch structure and the expected staged milestones that show students created commits, a feature branch, and a pushed remote branch.
