from __future__ import annotations

import argparse
import sys

from .grader import GitCommandError, grade_repository


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="repo-autograder",
        description=(
            "Grade a git repository against the key branch, commit, and push "
            "structure from mcallara/my-project."
        ),
    )
    parser.add_argument(
        "repo",
        nargs="?",
        default=".",
        help="Path to the repository to grade. Defaults to the current directory.",
    )
    parser.add_argument(
        "--remote",
        default="origin",
        help="Remote name to use for the push check. Defaults to 'origin'.",
    )
    parser.add_argument(
        "--skip-remote-check",
        action="store_true",
        help="Do not require pushed branches on the remote.",
    )
    parser.add_argument(
        "--strict-messages",
        action="store_true",
        help="Also require the same commit messages as the reference repository.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the report as JSON instead of human-readable text.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        report = grade_repository(
            args.repo,
            remote_name=args.remote,
            require_remote=not args.skip_remote_check,
            strict_messages=args.strict_messages,
        )
    except GitCommandError as error:
        parser.exit(2, f"Error: {error}\n")

    output = report.to_json() if args.json else report.to_text()
    sys.stdout.write(output)
    sys.stdout.write("\n")
    return 0 if report.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
