"""What counts as a claim, and -- just as important -- what does not.

Catching lies is easy if you are willing to scream at the truth as well. Half
of these tests exist to pin down the things the parser must *not* flag.
"""

from __future__ import annotations

from changelogcheck.parse import parse, refs_in_url


def hashes(text: str) -> list[str]:
    return [c.sha for c in parse(text).commits]


def versions(text: str) -> list[str]:
    return [r.version for r in parse(text).released]


# -- hashes it must find ---------------------------------------------------


def test_a_hash_in_a_code_span():
    assert hashes("- Fixed the loop (`a1b2c3d`)") == ["a1b2c3d"]


def test_a_hash_in_a_commit_url():
    text = "- Fixed ([abc](https://github.com/x/y/commit/0123456789abcdef0123))"
    assert hashes(text) == ["0123456789abcdef0123"]


def test_a_bare_hash():
    assert hashes("- Fixed in 1a2b3c4d5e") == ["1a2b3c4d5e"]


def test_the_same_hash_twice_on_a_line_is_one_claim():
    assert hashes("- `a1b2c3d` and again a1b2c3d") == ["a1b2c3d"]


# -- things it must NOT think are hashes -----------------------------------


def test_an_english_word_made_of_hex_letters_is_not_a_hash():
    """`defaced`, `acceded`, `deedbeef` -- seven-plus letters, all valid hex.

    This is why a bare token has to contain a digit. The cost is a real hash
    that happens to have no digits, which this parser will miss; the benefit is
    not putting a red cross next to the word "defaced". A checker that flags
    prose is a checker that gets switched off.
    """
    assert hashes("- The cache was defaced and the request acceded") == []


def test_a_version_number_is_not_a_hash():
    assert hashes("- Bumped to 1.2.0 and 2024-01-05") == []


def test_a_short_hex_string_is_not_a_hash():
    """Six characters is not enough for git to accept, and not enough here."""
    assert hashes("- Colour changed to #ff00ff (abc123)") == []


def test_a_hash_in_a_fenced_block_is_an_example():
    text = ("## [Unreleased]\n"
            "```\n"
            "git show 1234567890abcdef\n"
            "```\n")
    assert hashes(text) == []


def test_a_line_marked_ignore_is_left_alone():
    text = "- Upstream shipped 1234567abcd <!-- changelog-check: ignore -->"
    assert hashes(text) == []


# -- headings --------------------------------------------------------------


def test_the_keep_a_changelog_heading():
    text = "## [1.2.0] - 2024-01-05"
    release = parse(text).releases[0]
    assert (release.version, release.date) == ("1.2.0", "2024-01-05")


def test_headings_without_brackets_or_with_parentheses():
    assert versions("## 1.2.0 - 2024-01-05") == ["1.2.0"]
    assert versions("## [1.3.0] (2024-02-05)") == ["1.3.0"]
    assert versions("## v2.0.0") == ["v2.0.0"]


def test_a_prerelease_version():
    assert versions("## [1.0.0-rc.1] - 2024-01-05") == ["1.0.0-rc.1"]


def test_unreleased_is_not_a_released_version():
    changelog = parse("## [Unreleased]\n\n## [1.0.0] - 2024-01-05")
    assert [r.version for r in changelog.releases] == ["Unreleased", "1.0.0"]
    assert [r.version for r in changelog.released] == ["1.0.0"]
    assert changelog.releases[0].unreleased


def test_a_section_that_is_not_a_version_is_not_a_release():
    assert versions("## Notes on upgrading\n\n## Migration") == []


# -- links -----------------------------------------------------------------


def test_a_github_compare_link_names_two_tags():
    assert refs_in_url("https://github.com/x/y/compare/v1.1.0...v1.2.0") == \
        ("v1.1.0", "v1.2.0")


def test_a_release_tag_link_names_one():
    assert refs_in_url("https://github.com/x/y/releases/tag/v1.2.0") == ("v1.2.0",)


def test_a_plain_repository_link_claims_nothing_about_git():
    assert refs_in_url("https://github.com/x/y") == ()


def test_a_link_definition_is_parsed_with_its_refs():
    text = "[1.2.0]: https://github.com/x/y/compare/v1.1.0...v1.2.0"
    link = parse(text).links[0]
    assert link.version == "1.2.0"
    assert link.refs == ("v1.1.0", "v1.2.0")


def test_a_gitlab_compare_link_uses_two_dots():
    assert refs_in_url("https://gitlab.com/x/y/-/compare/v1.1.0...v1.2.0") == \
        ("v1.1.0", "v1.2.0")
