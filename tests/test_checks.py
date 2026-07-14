"""The other five checks, each against a real repository."""

from __future__ import annotations

import pytest

from changelogcheck.check import check
from changelogcheck.gitrepo import Git
from changelogcheck.parse import parse


def run(repo):
    return check(parse((repo.path / "CHANGELOG.md").read_text()), Git(repo.path))


def reasons(result) -> str:
    return "\n".join(p.reason for p in result.problems)


# -- check 1: commits ----------------------------------------------------


def test_a_real_hash_in_the_history_passes(repo):
    repo.commit("initial")
    sha = repo.commit("the fix")
    repo.changelog(f"# Changelog\n\n## [Unreleased]\n\n- Fixed it in `{sha[:7]}`\n")
    assert run(repo).ok


def test_an_invented_hash_is_caught(repo):
    repo.commit("initial")
    repo.changelog("# Changelog\n\n## [Unreleased]\n\n- Fixed it in `deadbee1234`\n")

    result = run(repo)
    assert not result.ok
    assert "does not exist" in reasons(result)


def test_the_full_forty_character_hash_works_too(repo):
    repo.commit("initial")
    sha = repo.commit("the fix")
    repo.changelog(f"# Changelog\n\n## [Unreleased]\n\n- Fixed in {sha}\n")
    assert run(repo).ok


def test_a_hash_in_a_commit_url_is_checked(repo):
    repo.commit("initial")
    sha = repo.commit("the fix")
    repo.changelog(
        f"# Changelog\n\n## [Unreleased]\n\n"
        f"- Fixed ([{sha[:7]}](https://github.com/x/y/commit/{sha}))\n")
    assert run(repo).ok


def test_a_hash_inside_a_fenced_block_is_illustration_not_a_claim(repo):
    """Changelogs paste sample commands. `git show abc1234` is not a promise."""
    repo.commit("initial")
    repo.changelog(
        "# Changelog\n\n## [Unreleased]\n\n"
        "Verify it yourself:\n\n"
        "```console\n$ git show 1234567890abcdef\n```\n")
    assert run(repo).ok


# -- check 2: versions need tags -----------------------------------------


def test_a_version_with_no_tag_is_caught(repo):
    repo.commit("initial")
    repo.changelog("# Changelog\n\n## [1.0.0] - 2024-01-01\n\n- Shipped\n")

    result = run(repo)
    assert not result.ok
    assert "has no git tag" in reasons(result)


def test_a_version_with_a_tag_passes(repo):
    repo.commit("initial")
    repo.tag("v1.0.0", date="2024-01-01")
    repo.changelog("# Changelog\n\n## [1.0.0] - 2024-01-01\n\n- Shipped\n")
    assert run(repo).ok


def test_unreleased_needs_no_tag(repo):
    """The one heading that promises nothing, and is therefore always honest."""
    repo.commit("initial")
    repo.changelog("# Changelog\n\n## [Unreleased]\n\n- Work in progress\n")
    assert run(repo).ok


def test_the_tag_may_be_spelled_with_or_without_the_v(repo):
    repo.commit("initial")
    repo.tag("1.0.0", date="2024-01-01")
    repo.changelog("# Changelog\n\n## [v1.0.0] - 2024-01-01\n\n- Shipped\n")
    assert run(repo).ok


# -- check 3: tags need entries (the other direction) --------------------


def test_a_tag_with_no_changelog_entry_is_caught(repo):
    """A release nobody wrote down. The check no format linter can express."""
    repo.commit("initial")
    repo.tag("v1.0.0", date="2024-01-01")
    repo.tag("v1.1.0", date="2024-02-01")
    repo.changelog("# Changelog\n\n## [1.0.0] - 2024-01-01\n\n- Shipped\n")

    result = run(repo)
    assert not result.ok
    assert "v1.1.0" in reasons(result)
    assert "no changelog entry" in reasons(result)


def test_a_tag_that_is_not_a_version_needs_no_entry(repo):
    """`nightly` and `latest` are tags. They are not releases."""
    repo.commit("initial")
    repo.tag("v1.0.0", date="2024-01-01")
    repo.tag("nightly", date="2024-01-02")
    repo.tag("latest", date="2024-01-02")
    repo.changelog("# Changelog\n\n## [1.0.0] - 2024-01-01\n\n- Shipped\n")
    assert run(repo).ok


# -- check 4: order --------------------------------------------------------


def test_versions_out_of_order_against_the_tag_dates_are_caught(repo):
    repo.commit("initial")
    repo.tag("v1.1.0", date="2024-01-10")
    repo.commit("more")
    repo.tag("v1.2.0", date="2024-01-20")

    # 1.1.0 listed above 1.2.0, but 1.2.0 is the newer tag.
    repo.changelog(
        "# Changelog\n\n"
        "## [1.1.0] - 2024-01-10\n\n- Older\n\n"
        "## [1.2.0] - 2024-01-20\n\n- Newer\n")

    result = run(repo)
    assert not result.ok
    assert "tagged earlier" in reasons(result)


def test_newest_first_is_correct(repo):
    repo.commit("initial")
    repo.tag("v1.1.0", date="2024-01-10")
    repo.commit("more")
    repo.tag("v1.2.0", date="2024-01-20")

    repo.changelog(
        "# Changelog\n\n"
        "## [1.2.0] - 2024-01-20\n\n- Newer\n\n"
        "## [1.1.0] - 2024-01-10\n\n- Older\n")
    assert run(repo).ok


# -- check 5: links --------------------------------------------------------


def test_a_compare_link_to_a_tag_that_does_not_exist_is_caught(repo):
    repo.commit("initial")
    repo.tag("v1.0.0", date="2024-01-01")

    repo.changelog(
        "# Changelog\n\n## [1.0.0] - 2024-01-01\n\n- Shipped\n\n"
        "[1.0.0]: https://github.com/x/y/compare/v0.9.0...v1.0.0\n")

    result = run(repo)
    assert not result.ok
    assert "v0.9.0" in reasons(result)
    assert "not a tag" in reasons(result)


def test_a_compare_link_between_real_tags_passes(repo):
    repo.commit("initial")
    repo.tag("v0.9.0", date="2024-01-01")
    repo.commit("more")
    repo.tag("v1.0.0", date="2024-01-05")

    repo.changelog(
        "# Changelog\n\n"
        "## [1.0.0] - 2024-01-05\n\n- Shipped\n\n"
        "## [0.9.0] - 2024-01-01\n\n- Before\n\n"
        "[1.0.0]: https://github.com/x/y/compare/v0.9.0...v1.0.0\n"
        "[0.9.0]: https://github.com/x/y/releases/tag/v0.9.0\n")
    assert run(repo).ok


def test_head_in_an_unreleased_compare_link_is_allowed(repo):
    repo.commit("initial")
    repo.tag("v1.0.0", date="2024-01-01")

    repo.changelog(
        "# Changelog\n\n"
        "## [Unreleased]\n\n- Coming\n\n"
        "## [1.0.0] - 2024-01-01\n\n- Shipped\n\n"
        "[Unreleased]: https://github.com/x/y/compare/v1.0.0...HEAD\n")
    assert run(repo).ok


# -- check 6: dates --------------------------------------------------------


def test_a_date_far_from_the_tag_date_is_caught(repo):
    repo.commit("initial")
    repo.tag("v1.0.0", date="2024-01-01")
    repo.changelog("# Changelog\n\n## [1.0.0] - 2024-03-15\n\n- Shipped\n")

    result = run(repo)
    assert not result.ok
    assert "days apart" in reasons(result)


def test_a_day_or_two_of_drift_is_not_a_lie(repo):
    """Tagging and announcing are different acts. Do not scream at the truth."""
    repo.commit("initial")
    repo.tag("v1.0.0", date="2024-01-01")
    repo.changelog("# Changelog\n\n## [1.0.0] - 2024-01-02\n\n- Shipped\n")
    assert run(repo).ok


def test_the_date_tolerance_is_configurable(repo):
    repo.commit("initial")
    repo.tag("v1.0.0", date="2024-01-01")
    repo.changelog("# Changelog\n\n## [1.0.0] - 2024-01-06\n\n- Shipped\n")

    changelog = parse((repo.path / "CHANGELOG.md").read_text())
    assert not check(changelog, Git(repo.path), date_tolerance=3).ok
    assert check(changelog, Git(repo.path), date_tolerance=10).ok


# -- the honest limits -----------------------------------------------------


def test_a_shallow_clone_warns_instead_of_failing(repo, tmp_path):
    """On a --depth 1 checkout every old commit looks invented. It is not.

    A tool that fails the build here is crying wolf, and a tool that cries wolf
    gets switched off -- at which point it protects nothing at all.
    """
    repo.commit("initial")
    sha = repo.commit("the fix")
    repo.commit("later")
    repo.changelog(f"# Changelog\n\n## [Unreleased]\n\n- Fixed in `{sha[:7]}`\n")
    repo.git("add", "CHANGELOG.md")
    repo.git("commit", "-m", "changelog")

    shallow = tmp_path.parent / "shallow"
    import subprocess
    subprocess.run(
        ("git", "clone", "--depth", "1", f"file://{repo.path}", str(shallow)),
        capture_output=True, check=True)

    changelog = parse((shallow / "CHANGELOG.md").read_text())
    result = check(changelog, Git(str(shallow)))

    assert result.ok
    assert "shallow" in result.skipped_reason


def test_no_repository_at_all_is_a_skip_not_a_pass(tmp_path):
    (tmp_path / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [Unreleased]\n\n- Fixed in `deadbee1`\n")

    result = check(parse((tmp_path / "CHANGELOG.md").read_text()), Git(str(tmp_path)))
    assert result.ok
    assert result.skipped_reason
