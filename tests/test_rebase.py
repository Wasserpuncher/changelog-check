"""The regression test. This is the bug the tool was built for.

On 14 July 2026 a rebase in the layer8 project rewrote three commits. Their
hashes changed. The changelog went on pointing at the old ones, and the file's
own header had promised, since its first day, that "the hashes are verifiable".
Anybody who had typed `git show <hash>` would have got "unknown revision" -- on
a page whose only selling point was that you could check it.

It was found by accident. Nothing had ever checked it.

The trap, and the reason a naive tool would have gone green: after a rebase the
old commits are unreachable, but they are *not gone*. They stay in the reflog,
and their objects stay on disk for a fortnight. So `git cat-file -e` -- the
obvious check, the one anybody writes first -- says yes.

Both halves are asserted below. The tool must catch it, and the naive check
must be shown to miss it. The second assertion is the one that matters: without
it, this file would only prove that some checker somewhere returned False.
"""

from __future__ import annotations

from changelogcheck.check import check
from changelogcheck.gitrepo import Git
from changelogcheck.parse import parse


def test_rebase_invalidates_hashes_that_still_exist_as_objects(repo):
    # A base, then three commits on a branch, exactly as in layer8.
    repo.commit("initial")
    repo.git("checkout", "-b", "feature")
    repo.commit("first")
    doomed = repo.commit("the one the changelog will name")
    repo.commit("third")

    # The changelog is written, and at this moment it is true.
    repo.changelog(f"""# Changelog

## [Unreleased]

### Fixed
- The retry loop, in `{doomed[:8]}`.
""")

    before = check(parse((repo.path / "CHANGELOG.md").read_text()), Git(repo.path))
    assert before.ok, "the changelog was true when it was written"

    # Somebody moves main on, and rebases the branch onto it. Three commits are
    # rewritten. This is not an exotic operation; it is Tuesday.
    repo.git("checkout", "main")
    repo.commit("meanwhile, on main")
    repo.git("checkout", "feature")
    repo.git("rebase", "main")

    # The changelog was not touched. It now names a commit that is not in the
    # history of HEAD.
    after = check(parse((repo.path / "CHANGELOG.md").read_text()), Git(repo.path))

    assert not after.ok, "the rebase orphaned the hash and the tool must say so"
    assert len(after.problems) == 1
    problem = after.problems[0]
    assert problem.subject == doomed[:8]
    assert "not in the history" in problem.reason

    # And now the half that gives the test its teeth.
    #
    # The old object is still there. A checker built on `git cat-file -e` --
    # which is what you write if you have not thought about this for long
    # enough -- would look at this repository and report no problems at all.
    assert repo.object_exists(doomed), (
        "precondition: the orphaned object must still exist, otherwise this "
        "test is not reproducing the bug")

    # Same object, same repository, same moment. The two questions disagree,
    # and only one of them is the question a reader is asking.
    git = Git(repo.path)
    assert git.object_exists(doomed) is True
    assert git.is_ancestor(doomed) is False

    # The error message must not merely say "missing". It has to tell the
    # author why `git show` still works on their machine and will not work on
    # anybody else's -- otherwise the report reads as a false positive and gets
    # dismissed, which is how a true report does its damage.
    assert "reflog" in problem.detail
    assert "rebase" in problem.detail


def test_amend_is_the_same_bug_in_miniature(repo):
    """`git commit --amend` rewrites one commit. Same trap, smaller."""
    repo.commit("initial")
    original = repo.commit("fix the thing")

    repo.changelog(f"# Changelog\n\n## [Unreleased]\n\n- Fixed ({original[:10]})\n")
    assert check(parse((repo.path / "CHANGELOG.md").read_text()), Git(repo.path)).ok

    repo.git("commit", "--amend", "-m", "fix the thing, but with a better message")

    result = check(parse((repo.path / "CHANGELOG.md").read_text()), Git(repo.path))
    assert not result.ok
    assert repo.object_exists(original), "the pre-amend object is still on disk"
    assert "not in the history" in result.problems[0].reason


def test_a_commit_on_another_branch_is_not_in_the_history(repo):
    """The object exists, is reachable, is perfectly healthy -- and is not ours.

    A hash cherry-picked out of a feature branch that never merged is not a
    lie anybody tells on purpose. It is what happens when you copy a hash out
    of a pull request before it is squashed.
    """
    repo.commit("initial")
    repo.git("checkout", "-b", "never-merged")
    stray = repo.commit("work that never landed")
    repo.git("checkout", "main")

    repo.changelog(f"# Changelog\n\n## [Unreleased]\n\n- Shipped `{stray[:9]}`\n")

    result = check(parse((repo.path / "CHANGELOG.md").read_text()), Git(repo.path))
    assert not result.ok
    assert repo.object_exists(stray)
    assert "not in the history" in result.problems[0].reason
