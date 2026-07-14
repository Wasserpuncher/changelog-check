"""The six checks.

Each one compares something the changelog asserts against something git knows.
None of them reads the prose, and none of them ever will: whether "fixed a race
in the scheduler" is true is a question for a human with the diff open.

What a machine can settle is narrower and, it turns out, is where the lies
actually live -- because these are the claims nobody re-checks after the day
they were written.
"""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass

from .gitrepo import Git, Tag
from .parse import Changelog, normalise

# Tags that name a release. `nightly`, `latest` and `sdk-2` are tags too, and
# demanding a changelog entry for them would be noise.
DEFAULT_TAG_PATTERN = r"^v?\d+(\.\d+)*([-+.][0-9A-Za-z.-]+)?$"

DEFAULT_DATE_TOLERANCE = 3


@dataclass(frozen=True)
class Problem:
    line: int | None
    subject: str
    reason: str
    detail: str = ""


@dataclass
class Result:
    problems: list[Problem]
    checked: int
    skipped_reason: str = ""

    @property
    def ok(self) -> bool:
        return not self.problems


def check(changelog: Changelog, git: Git, *,
          tag_pattern: str = DEFAULT_TAG_PATTERN,
          date_tolerance: int = DEFAULT_DATE_TOLERANCE) -> Result:
    problems: list[Problem] = []

    # Without a history there is nothing to check against. This is not a
    # loophole, it is an honest limit: CI systems clone with --depth 1 and
    # without tags, and on such a checkout every commit in the changelog looks
    # invented. A tool that fails the build there would be crying wolf, and a
    # tool that cries wolf gets switched off.
    if not git.is_repo():
        return Result([], 0, "not a git repository")
    if not git.has_commits():
        return Result([], 0, "the repository has no commits")
    if git.is_shallow():
        return Result([], 0, "shallow clone -- the history is not here to check against")

    tags = git.tags()
    release_tags = [t for t in tags if re.match(tag_pattern, t.name)]
    by_version = {t.version: t for t in tags}

    problems += _commits_in_history(changelog, git)
    problems += _versions_have_tags(changelog, by_version)
    problems += _tags_have_entries(changelog, release_tags)
    problems += _order_matches_tag_dates(changelog, by_version)
    problems += _links_point_at_tags(changelog, git, by_version)
    problems += _dates_match_tags(changelog, by_version, date_tolerance)

    checked = (len(changelog.commits)
               + len(changelog.released)
               + len(release_tags)
               + sum(len(link.refs) for link in changelog.links))

    return Result(problems, checked)


def _commits_in_history(changelog: Changelog, git: Git) -> list[Problem]:
    """Check 1. Every commit named in the changelog is an ancestor of HEAD.

    The distinction between "this object exists" and "this commit is in the
    history" is the reason this program exists. See Git.object_exists.
    """
    problems = []
    for ref in changelog.commits:
        if git.is_ancestor(ref.sha):
            continue

        if git.object_exists(ref.sha):
            reason = (f"commit {ref.sha} is not in the history of HEAD "
                      f"-- though the object still exists")
            detail = (
                "The object is reachable from the reflog, so `git cat-file -e` "
                "would say yes and `git show` still works for you, today, on "
                "this machine. It will not work for a reader who clones the "
                "repository, and it will stop working for you when git next "
                "runs its garbage collection.\n"
                "This is what a rebase, an amend or a squash does to a hash "
                "that was written down before it.")
        else:
            reason = f"commit {ref.sha} does not exist in this repository"
            detail = ("No such object. Either the hash is from a different "
                      "repository, or it was never real.")

        problems.append(Problem(ref.line, ref.sha, reason, detail))
    return problems


def _versions_have_tags(changelog: Changelog, by_version: dict[str, Tag]) -> list[Problem]:
    """Check 2. Every released version in the changelog has a git tag.

    A version heading says: this shipped. If no tag was ever cut, it did not.
    `[Unreleased]` is exempt, because it is the one heading that promises
    nothing -- which is precisely why it exists.
    """
    problems = []
    for release in changelog.released:
        if normalise(release.version) in by_version:
            continue
        problems.append(Problem(
            release.line, release.label,
            f"version {release.version} has no git tag",
            "The changelog says this version was released. There is no tag for "
            "it. Either the release did not happen -- in which case the entry "
            "belongs under [Unreleased] -- or the tag was never pushed."))
    return problems


def _tags_have_entries(changelog: Changelog, release_tags: list[Tag]) -> list[Problem]:
    """Check 3. Every git tag has a changelog entry. The other direction.

    This is the check the format linters cannot even express, because it starts
    in git and not in the file. A release with no entry is exactly as much of a
    lie as an entry with no release: the changelog claims to be the list of what
    shipped, and something shipped that is not on the list.
    """
    documented = {normalise(r.version) for r in changelog.released}
    problems = []
    for tag in release_tags:
        if tag.version in documented:
            continue
        problems.append(Problem(
            None, tag.name,
            f"tag {tag.name} ({tag.date}) has no changelog entry",
            "Something was released and the changelog does not mention it. A "
            "reader upgrading to this version has no way to find out what "
            "changed."))
    return problems


def _order_matches_tag_dates(changelog: Changelog,
                             by_version: dict[str, Tag]) -> list[Problem]:
    """Check 4. The changelog's order agrees with when the tags were made.

    A changelog is read top-down as a story: the newest release is first. If
    1.2.0 sits above 1.3.0 but 1.3.0 was tagged first, then one of the two is
    in the wrong place and the reader is being told the wrong story about what
    came after what.
    """
    dated = [(r, by_version[normalise(r.version)])
             for r in changelog.released
             if normalise(r.version) in by_version]

    problems = []
    for (release, tag), (next_release, next_tag) in zip(dated, dated[1:]):
        # In file order the newer release comes first, so each tag date must be
        # >= the one below it.
        if tag.date < next_tag.date:
            problems.append(Problem(
                release.line, release.label,
                f"{release.version} is listed above {next_release.version}, "
                f"but was tagged earlier",
                f"{tag.name} was tagged {tag.date}; "
                f"{next_tag.name} was tagged {next_tag.date}. "
                f"The changelog reads newest-first, so this order tells the "
                f"reader that {release.version} came after "
                f"{next_release.version}. It did not."))
    return problems


def _links_point_at_tags(changelog: Changelog, git: Git,
                         by_version: dict[str, Tag]) -> list[Problem]:
    """Check 5. The refs named in comparison links resolve.

    `[1.2.0]: .../compare/v1.1.0...v1.2.0` is a promise that both of those refs
    exist -- it is a link a reader will click, and a 404 on the page whose job
    is to prove the release happened is its own small scandal.

    HEAD is allowed: `.../compare/v1.2.0...HEAD` under [Unreleased] is correct
    and idiomatic.
    """
    problems = []
    for link in changelog.links:
        for ref in link.refs:
            if ref.upper() in ("HEAD", "MASTER", "MAIN", "TRUNK", "DEVELOP"):
                continue
            if normalise(ref) in by_version or git.ref_exists(ref):
                continue
            problems.append(Problem(
                link.line, f"[{link.version}]",
                f"the link points at {ref}, which is not a tag in this repository",
                f"{link.url}\nA reader who clicks this gets a 404, on the link "
                f"whose only job is to prove the release is real."))
    return problems


def _dates_match_tags(changelog: Changelog, by_version: dict[str, Tag],
                      tolerance: int) -> list[Problem]:
    """Check 6. The date in the entry is near the date of the tag.

    Near, not equal. Tagging and publishing are different acts and a day or two
    between them is normal life, not a lie. Ten days apart is somebody typing a
    date from memory -- and once a reader catches one wrong date, every other
    date on the page becomes a guess.
    """
    problems = []
    for release in changelog.released:
        tag = by_version.get(normalise(release.version))
        if tag is None or release.date is None:
            continue  # already reported by check 2, or no date to check

        try:
            claimed = datetime.date.fromisoformat(release.date)
            actual = datetime.date.fromisoformat(tag.date)
        except ValueError:
            continue

        drift = abs((claimed - actual).days)
        if drift <= tolerance:
            continue

        problems.append(Problem(
            release.line, release.label,
            f"dated {release.date}, but {tag.name} was tagged {tag.date} "
            f"({drift} days apart)",
            f"A tolerance of {tolerance} day(s) is allowed, because tagging and "
            f"announcing are not the same act. {drift} is not a rounding error."))
    return problems
