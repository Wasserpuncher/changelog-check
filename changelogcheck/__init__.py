"""changelog-check -- does the CHANGELOG tell the truth about the git history?

A changelog is a set of claims about a repository: this commit fixed that, this
version shipped on that date, this tag exists. Format linters check whether the
claims are *shaped* right. This checks whether they are *true*.
"""

from .check import Problem, Result, check
from .gitrepo import Git
from .parse import Changelog, parse

__version__ = "1.0.0"

__all__ = ["Changelog", "Git", "Problem", "Result", "check", "parse"]
