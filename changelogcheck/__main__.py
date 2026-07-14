"""CLI: hold a changelog to what the git history actually says."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys

from .check import DEFAULT_DATE_TOLERANCE, DEFAULT_TAG_PATTERN, check
from .gitrepo import Git
from .parse import parse

RED = "\033[31m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
DIM = "\033[2m"
RESET = "\033[0m"


def _repo_root(start: str) -> str:
    """The top of the working tree the changelog lives in.

    A changelog is checked against *its own* repository, not against whatever
    happens to be the current directory.
    """
    result = subprocess.run(
        ("git", "rev-parse", "--show-toplevel"),
        cwd=start, capture_output=True, text=True)
    if result.returncode == 0:
        return result.stdout.strip()
    return start


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="changelog-check",
        description="Check that a CHANGELOG tells the truth about the git "
                    "history: that its commits are in it, that its versions "
                    "were tagged, and that its tags were written down.")
    parser.add_argument("changelog", nargs="?", default="CHANGELOG.md")
    parser.add_argument("--repo", default=None,
                        help="the repository to check against "
                             "(default: the one the changelog is in)")
    parser.add_argument("--tag-pattern", default=DEFAULT_TAG_PATTERN,
                        help="which tags are release tags and therefore need an "
                             "entry (default: things that look like versions)")
    parser.add_argument("--date-tolerance", type=int, default=DEFAULT_DATE_TOLERANCE,
                        help=f"days an entry's date may differ from its tag's "
                             f"(default: {DEFAULT_DATE_TOLERANCE})")
    parser.add_argument("--strict", action="store_true",
                        help="fail instead of warning when the history is not "
                             "there to check against (shallow clone, no tags)")
    parser.add_argument("--no-color", action="store_true")
    args = parser.parse_args(argv)

    colour = not args.no_color and sys.stdout.isatty()
    red, green, yellow, dim, reset = (
        (RED, GREEN, YELLOW, DIM, RESET) if colour else ("", "", "", "", ""))

    if not os.path.exists(args.changelog):
        print(f"changelog-check: {args.changelog}: no such file", file=sys.stderr)
        return 2

    with open(args.changelog, encoding="utf-8") as handle:
        changelog = parse(handle.read())

    here = os.path.dirname(os.path.abspath(args.changelog)) or "."
    root = args.repo or _repo_root(here)

    result = check(changelog, Git(root),
                   tag_pattern=args.tag_pattern,
                   date_tolerance=args.date_tolerance)

    # Nothing to check against. Say so out loud -- a silent pass here is how a
    # checker quietly stops checking and nobody notices for a year.
    if result.skipped_reason:
        print(f"{yellow}!{reset} changelog-check: not checked "
              f"({result.skipped_reason}).")
        print(f"{dim}  {len(changelog.commits)} commit(s) and "
              f"{len(changelog.released)} version(s) went unverified. "
              f"The check runs in any full clone.{reset}")
        return 1 if args.strict else 0

    for problem in result.problems:
        where = f"{args.changelog}:{problem.line}" if problem.line else "git"
        print(f"{red}✗{reset} {where}  {problem.subject}")
        print(f"  {problem.reason}")
        for line in problem.detail.splitlines():
            print(f"{dim}  {line}{reset}")
        print()

    if result.problems:
        print(f"{red}{len(result.problems)} problem(s){reset}"
              f"{dim} in {result.checked} checked claim(s){reset}")
        return 1

    print(f"{green}{result.checked} claim(s) check out{reset}"
          f"{dim} -- commits are in the history, versions are tagged, "
          f"tags are written down{reset}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
