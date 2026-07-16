# Changelog

All notable changes to this project are documented here.

This file is checked by the tool it documents. If it ever names a commit that
is not in the history, or a version that was never tagged, CI fails.

## [1.0.0] - 2026-07-16

### Added
- A GitHub Action: `uses: Wasserpuncher/changelog-check@v1` runs this check in
  one CI step.
- The six checks: commit hashes must be ancestors of HEAD, versions must have
  tags, tags must have entries, the order must match the tag dates, comparison
  links must point at real tags, and dates must be near their tag's.
- `--strict`, `--date-tolerance`, `--tag-pattern`.
