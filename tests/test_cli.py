"""The command line: exit codes, and what it prints when it is unhappy.

An exit code is the only part of a checker that CI reads. Getting it wrong in
the quiet direction -- exit 0 on a broken changelog -- would make this program
an alibi rather than a check, which is the specific failure it exists to
prevent.
"""

from __future__ import annotations

import pytest

from changelogcheck.__main__ import main


def test_exit_zero_when_the_changelog_is_true(repo, capsys, monkeypatch):
    repo.commit("initial")
    sha = repo.commit("the fix")
    repo.tag("v1.0.0", date="2024-01-01")
    repo.changelog(
        f"# Changelog\n\n## [1.0.0] - 2024-01-01\n\n- Fixed in `{sha[:7]}`\n")

    code = main([str(repo.path / "CHANGELOG.md"), "--no-color"])
    assert code == 0
    assert "check out" in capsys.readouterr().out


def test_exit_one_on_a_broken_hash(repo, capsys):
    repo.commit("initial")
    repo.changelog("# Changelog\n\n## [Unreleased]\n\n- Fixed in `deadbee1234`\n")

    code = main([str(repo.path / "CHANGELOG.md"), "--no-color"])
    assert code == 1
    assert "✗" in capsys.readouterr().out


def test_the_report_names_the_file_and_the_line(repo, capsys):
    repo.commit("initial")
    repo.changelog(
        "# Changelog\n"
        "\n"
        "## [Unreleased]\n"
        "\n"
        "- Fixed in `deadbee1234`\n")

    main([str(repo.path / "CHANGELOG.md"), "--no-color"])
    out = capsys.readouterr().out
    assert "CHANGELOG.md:5" in out, "the hash is on line 5 and the author has to find it"


def test_exit_two_when_the_file_is_not_there(capsys):
    assert main(["/nonexistent/CHANGELOG.md", "--no-color"]) == 2


def test_a_shallow_clone_exits_zero_but_says_so(repo, tmp_path, capsys):
    repo.commit("initial")
    sha = repo.commit("the fix")
    repo.changelog(f"# Changelog\n\n## [Unreleased]\n\n- Fixed in `{sha[:7]}`\n")
    repo.git("add", "CHANGELOG.md")
    repo.git("commit", "-m", "changelog")

    shallow = tmp_path.parent / "shallow-cli"
    import subprocess
    subprocess.run(
        ("git", "clone", "--depth", "1", f"file://{repo.path}", str(shallow)),
        capture_output=True, check=True)

    code = main([str(shallow / "CHANGELOG.md"), "--no-color"])
    out = capsys.readouterr().out

    assert code == 0
    assert "not checked" in out
    assert "unverified" in out, "a silent pass is how a checker stops checking"


def test_strict_refuses_to_pass_what_it_could_not_check(repo, tmp_path, capsys):
    repo.commit("initial")
    repo.changelog("# Changelog\n\n## [Unreleased]\n\n- Something\n")
    repo.git("add", "CHANGELOG.md")
    repo.git("commit", "-m", "changelog")

    shallow = tmp_path.parent / "shallow-strict"
    import subprocess
    subprocess.run(
        ("git", "clone", "--depth", "1", f"file://{repo.path}", str(shallow)),
        capture_output=True, check=True)

    assert main([str(shallow / "CHANGELOG.md"), "--no-color", "--strict"]) == 1


def test_it_finds_the_repository_the_changelog_lives_in(repo, capsys, tmp_path):
    """Run from anywhere; the changelog is checked against its own repository."""
    repo.commit("initial")
    repo.tag("v1.0.0", date="2024-01-01")
    repo.changelog("# Changelog\n\n## [1.0.0] - 2024-01-01\n\n- Shipped\n")

    import os
    os.chdir(tmp_path.parent)
    assert main([str(repo.path / "CHANGELOG.md"), "--no-color"]) == 0
