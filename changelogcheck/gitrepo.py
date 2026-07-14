"""The git side of the question. Everything here shells out to git itself.

There is no git library in this program on purpose. A reimplementation of
ancestry in Python would be a second opinion, and the whole value of this tool
is that it gives the *same* answer the reader gets when they type `git show`.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class Tag:
    name: str          # as git spells it: `v1.2.0`
    version: str       # normalised: `1.2.0`
    date: str          # YYYY-MM-DD, the tagger's date for annotated tags


class NotARepo(Exception):
    pass


class Git:
    def __init__(self, root: str):
        self.root = root

    def _run(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ("git", *args),
            cwd=self.root,
            capture_output=True,
            text=True,
        )

    def _ok(self, *args: str) -> bool:
        return self._run(*args).returncode == 0

    def _out(self, *args: str) -> str:
        result = self._run(*args)
        if result.returncode != 0:
            raise NotARepo(result.stderr.strip())
        return result.stdout.strip()

    # -- the state of the repository -------------------------------------

    def is_repo(self) -> bool:
        return self._ok("rev-parse", "--git-dir")

    def is_shallow(self) -> bool:
        return self._run("rev-parse", "--is-shallow-repository").stdout.strip() == "true"

    def has_commits(self) -> bool:
        return self._ok("rev-parse", "--verify", "HEAD")

    # -- the two questions that are not the same question -----------------

    def object_exists(self, sha: str) -> bool:
        """Is there a commit object with this hash anywhere in the repository?

        **This is the question you must not ask.** It is what `git cat-file -e`
        answers, it is the obvious check, and it is wrong.

        After a rebase the old commits are unreachable but they are not gone:
        they sit in the reflog, and their objects stay on disk until git
        garbage-collects them, which by default is a fortnight away. For those
        two weeks this returns True for a commit that no longer exists in any
        history a reader can reach -- so the naive checker goes green, the
        changelog is already lying, and the tool that was meant to catch it
        agrees with the lie.

        It is here for exactly one reason: when `is_ancestor` says no, this
        tells us *why*, and "the object is in your reflog but not in your
        history" is a far more useful sentence than "no such commit".
        """
        return self._ok("cat-file", "-e", f"{sha}^{{commit}}")

    def is_ancestor(self, sha: str) -> bool:
        """Is this commit actually in the history of HEAD?

        This is the question. A reader who types `git log` sees the ancestors
        of HEAD and nothing else, so a changelog is telling the truth about a
        commit if, and only if, this returns True.
        """
        return self._ok("merge-base", "--is-ancestor", sha, "HEAD")

    # -- tags --------------------------------------------------------------

    def tags(self) -> list[Tag]:
        """Every tag, with the date it was made, oldest first.

        `creatordate` is the tagger's date on an annotated tag and the commit
        date on a lightweight one, which is in both cases the date a human
        would call the release date.
        """
        from .parse import normalise

        out = self._out(
            "for-each-ref",
            "--format=%(refname:short)%09%(creatordate:short)",
            "refs/tags",
        )
        tags = []
        for line in out.splitlines():
            if "\t" not in line:
                continue
            name, date = line.split("\t", 1)
            tags.append(Tag(name=name, version=normalise(name.strip()),
                            date=date.strip()))
        return sorted(tags, key=lambda t: t.date)

    def ref_exists(self, ref: str) -> bool:
        """Does this ref resolve? Used for the refs named in compare links."""
        return self._ok("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
