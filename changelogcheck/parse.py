"""Find the falsifiable claims in a CHANGELOG.

A changelog is mostly prose, and prose needs a human. "Fixed a race in the
scheduler" cannot be checked by a machine -- it may be a lie, and this program
will never know.

But four things in a changelog point at objects that either exist or do not:

    ## [1.2.0] - 2024-01-05          a version, claiming a release happened
    Fixed the retry loop (`a1b2c3d`)  a commit, claiming it is in the history
    [1.2.0]: .../compare/v1.1.0...v1.2.0   a link, claiming two tags exist
    - 2024-01-05                     a date, claiming when the tag was cut

Those are the claims. This module extracts them, and nothing else.

The parser is deliberately tolerant. Keep a Changelog is the common shape, but
a tool that rejects a changelog for putting the date in the wrong place is a
format linter, and there are five of those already. The question here is not
whether the file is pretty. It is whether the file is true.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# `## [1.2.0] - 2024-01-05`, `## 1.2.0 (2024-01-05)`, `## [Unreleased]`.
# The brackets are optional because plenty of real changelogs omit them, and a
# missing bracket is a formatting opinion, not an untruth.
HEADING = re.compile(
    r"^\s{0,3}##\s+"
    r"\[?(?P<version>[^\]\s]+?)\]?"
    r"(?:\s*[-–(]\s*(?P<date>\d{4}-\d{2}-\d{2}))?"
    r"\s*\)?\s*$"
)

# `[1.2.0]: https://github.com/x/y/compare/v1.1.0...v1.2.0`
LINK_DEF = re.compile(r"^\s{0,3}\[(?P<version>[^\]]+)\]:\s*(?P<url>\S+)\s*$")

# A version is something that starts with a digit, optionally behind a `v`.
# Anything else under a `##` -- "Notes", "Migration" -- is a section, not a
# release, and gets left alone.
VERSION = re.compile(r"^v?\d+(?:\.\d+)*(?:[-+.][0-9A-Za-z.-]+)?$")

UNRELEASED = re.compile(r"^unreleased$", re.IGNORECASE)

# What counts as a commit reference. This is the one place where being greedy
# would be worse than being narrow: a false positive puts a red cross next to
# an innocent word, the author switches the tool off, and then it protects
# nothing at all.
#
# So a bare word is only a hash if it contains a digit. `defaced` and `acceded`
# are seven letters long and entirely made of hex digits; they are also English.
# A real hash without a single digit exists -- odds are about 1 in 700 for a
# seven-character prefix -- and this parser will miss it. That is a deliberate
# trade, and it is written down in the README rather than hidden here.
HASH = r"[0-9a-f]{7,40}"
CODE_SPAN_HASH = re.compile(rf"`({HASH})`")
URL_HASH = re.compile(rf"/commits?/({HASH})\b")
BARE_HASH = re.compile(rf"(?<![0-9a-zA-Z/`._-])({HASH})(?![0-9a-zA-Z/`._-])")
HAS_DIGIT = re.compile(r"\d")

# A line the author has told us to leave alone.
IGNORE = re.compile(r"<!--\s*changelog-check:\s*ignore\s*-->")


@dataclass(frozen=True)
class Release:
    """A `## [1.2.0] - 2024-01-05` heading."""

    version: str
    date: str | None
    line: int
    unreleased: bool = False

    @property
    def label(self) -> str:
        return "[Unreleased]" if self.unreleased else f"[{self.version}]"


@dataclass(frozen=True)
class CommitRef:
    """A commit hash mentioned somewhere in the prose."""

    sha: str
    line: int


@dataclass(frozen=True)
class LinkDef:
    """A link definition, and the git refs its URL claims exist.

    `.../compare/v1.1.0...v1.2.0` names two. `.../releases/tag/v1.2.0` names
    one. A URL that names none (a plain repository link) is not a claim about
    git at all, and is left alone.
    """

    version: str
    url: str
    line: int
    refs: tuple[str, ...] = ()


@dataclass
class Changelog:
    releases: list[Release] = field(default_factory=list)
    commits: list[CommitRef] = field(default_factory=list)
    links: list[LinkDef] = field(default_factory=list)

    @property
    def released(self) -> list[Release]:
        """The releases that claim to have happened. Unreleased claims nothing."""
        return [r for r in self.releases if not r.unreleased]


# `https://github.com/x/y/compare/v1.1.0...v1.2.0` -> ("v1.1.0", "v1.2.0")
COMPARE = re.compile(r"/compare/(?P<a>[^./][^/]*?)(?:\.{2,3})(?P<b>[^/?#]+)/?$")
TAG_URL = re.compile(r"/(?:releases/tag|tags|tree)/(?P<tag>[^/?#]+)/?$")


def refs_in_url(url: str) -> tuple[str, ...]:
    """The git refs a link URL claims exist.

    GitLab and Gitea spell compare URLs differently from GitHub, so the match
    is on the shape of the path, not on the host.
    """
    url = url.rstrip("/")
    compare = COMPARE.search(url)
    if compare:
        return (compare.group("a"), compare.group("b"))
    tag = TAG_URL.search(url)
    if tag:
        return (tag.group("tag"),)
    return ()


def parse(text: str) -> Changelog:
    """Pull the checkable claims out of a changelog."""
    out = Changelog()
    in_fence = False

    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()

        # A fenced code block is an example, not a claim. Changelogs paste
        # sample output and migration snippets into them, and a hash in a
        # snippet is illustration.
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence or IGNORE.search(line):
            continue

        link = LINK_DEF.match(line)
        if link:
            url = link.group("url")
            out.links.append(LinkDef(
                version=link.group("version").strip(),
                url=url,
                line=number,
                refs=refs_in_url(url),
            ))
            continue

        heading = HEADING.match(line)
        if heading:
            version = heading.group("version").strip()
            if UNRELEASED.match(version):
                out.releases.append(Release(version, heading.group("date"),
                                            number, unreleased=True))
                continue
            if VERSION.match(version):
                out.releases.append(Release(version, heading.group("date"), number))
                continue
            # Not a version heading. Fall through: a `## Notes` section can
            # still mention a commit.

        for sha in _hashes(line):
            out.commits.append(CommitRef(sha, number))

    return out


def _hashes(line: str) -> list[str]:
    """Every commit hash on one line, in the order they appear, without repeats.

    A hash inside a code span or a `/commit/` URL is taken as written. A bare
    one has to earn it by containing a digit -- see HASH above.
    """
    found: list[str] = []

    def add(sha: str) -> None:
        if sha not in found:
            found.append(sha)

    for match in CODE_SPAN_HASH.finditer(line):
        add(match.group(1))
    for match in URL_HASH.finditer(line):
        add(match.group(1))
    for match in BARE_HASH.finditer(line):
        sha = match.group(1)
        if HAS_DIGIT.search(sha):
            add(sha)

    return found


def normalise(version: str) -> str:
    """`v1.2.0` and `1.2.0` are the same release wearing different hats."""
    return version[1:] if version[:1] in ("v", "V") else version
