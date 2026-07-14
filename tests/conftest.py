"""Real git repositories in real temporary directories.

Not one call to git is mocked in this suite, and that is a deliberate decision
rather than a stylistic one.

The bug this tool exists to catch -- a hash that survives a rebase in the
reflog, so that the object still exists while the commit no longer does -- is a
behaviour of git itself. A fake git would be written from my understanding of
git, which is exactly the understanding that was wrong in the first place. It
would agree with me, the tests would pass, and the tool would still be broken.

So every test below runs `git init`, makes commits, cuts tags, and in one case
performs an actual rebase, and then asks the real git what it thinks.
"""

from __future__ import annotations

import subprocess

import pytest


class Repo:
    """A git repository you can lie about."""

    def __init__(self, path):
        self.path = path
        # Each commit touches its own file. Counting the log instead would
        # reuse a filename across branches and turn a rebase into a merge
        # conflict -- which is a bug in the fixture, not in git.
        self._n = 0
        self.git("init", "-b", "main")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "Test")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "tag.gpgsign", "false")

    def git(self, *args: str, check: bool = True) -> str:
        result = subprocess.run(
            ("git", *args), cwd=self.path,
            capture_output=True, text=True)
        if check and result.returncode != 0:
            raise AssertionError(
                f"git {' '.join(args)} failed:\n{result.stderr}")
        return result.stdout.strip()

    def commit(self, message: str, *, date: str | None = None) -> str:
        """Make a commit that touches a file, and return its full hash."""
        self._n += 1
        name = f"file{self._n}.txt"
        (self.path / name).write_text(f"{message}\n")
        self.git("add", name)

        if date:
            stamp = f"{date}T12:00:00"
            subprocess.run(
                ("git", "commit", "-m", message),
                cwd=self.path, capture_output=True, text=True,
                env={**_env(), "GIT_AUTHOR_DATE": stamp,
                     "GIT_COMMITTER_DATE": stamp},
                check=True)
        else:
            self.git("commit", "-m", message)
        return self.git("rev-parse", "HEAD")

    def tag(self, name: str, *, date: str | None = None,
            annotated: bool = True) -> None:
        if not annotated:
            self.git("tag", name)
            return
        stamp = f"{date}T12:00:00" if date else None
        env = _env()
        if stamp:
            env = {**env, "GIT_COMMITTER_DATE": stamp}
        subprocess.run(
            ("git", "tag", "-a", name, "-m", name),
            cwd=self.path, capture_output=True, text=True,
            env=env, check=True)

    def changelog(self, text: str):
        path = self.path / "CHANGELOG.md"
        path.write_text(text)
        return path

    def object_exists(self, sha: str) -> bool:
        """The naive check -- `git cat-file -e`. The one that gets it wrong."""
        return subprocess.run(
            ("git", "cat-file", "-e", f"{sha}^{{commit}}"),
            cwd=self.path, capture_output=True).returncode == 0


def _env() -> dict:
    import os
    return {**os.environ,
            "GIT_AUTHOR_NAME": "Test",
            "GIT_AUTHOR_EMAIL": "test@example.com",
            "GIT_COMMITTER_NAME": "Test",
            "GIT_COMMITTER_EMAIL": "test@example.com"}


@pytest.fixture
def repo(tmp_path) -> Repo:
    return Repo(tmp_path)
