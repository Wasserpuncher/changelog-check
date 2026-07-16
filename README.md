# changelog-check

**Your CHANGELOG makes claims about the git history. This checks them.**

The changelog in one of my projects had promised, in its own header, since the
day it was written:

> The hashes are verifiable. There are no invented version numbers here.

Nobody had ever verified them. On 14 July 2026 a rebase rewrote three commits.
The hashes changed. The changelog went on naming the old ones, and every one of
them was now a `git show` that ends in `unknown revision` — on a page whose only
selling point was that you could check it.

It was found by accident, while looking for something else.

## The mistake you make first

The obvious check is `git cat-file -e <hash>`: does this commit exist? It is one
line, it is fast, and **it would not have caught this.**

After a rebase the old commits are unreachable, but they are not gone. They sit
in the reflog, and their objects stay on disk until git garbage-collects them —
by default, a fortnight later. So for two weeks `cat-file` says *yes* about a
commit that no reader will ever be able to fetch. The changelog is already
lying, and the checker agrees with it.

The question is not whether the object exists. It is whether the commit is an
**ancestor of HEAD** — because that is the history a reader gets when they clone,
and it is the only history that counts:

```
git merge-base --is-ancestor <hash> HEAD
```

That single distinction is the reason this tool exists. Everything else is
bookkeeping around it.

<!-- readme-check: skip=needs-a-rebased-repo -->
```console
$ changelog-check
✗ CHANGELOG.md:6  4ddcac08
  commit 4ddcac08 is not in the history of HEAD -- though the object still exists
  The object is reachable from the reflog, so `git cat-file -e` would say yes
  and `git show` still works for you, today, on this machine. It will not work
  for a reader who clones the repository, and it will stop working for you when
  git next runs its garbage collection.
  This is what a rebase, an amend or a squash does to a hash that was written
  down before it.

1 problem(s) in 1 checked claim(s)
```

## What it checks

Six things, and each one is a claim git can settle:

1. **Every commit hash** named in the changelog is an ancestor of HEAD — not
   merely an object that exists.
2. **Every version heading** (`## [1.2.0]`) has a real git tag. `[Unreleased]`
   is exempt; it is the one heading that promises nothing.
3. **Every git tag has a changelog entry.** *The other direction.* A release
   nobody wrote down is exactly as much of a lie as an entry with no release —
   the changelog claims to be the list of what shipped, and something shipped
   that is not on the list. No format linter can express this check, because it
   starts in git and not in the file.
4. **The order** of the versions matches the order the tags were actually cut.
5. **The comparison links** (`[1.2.0]: .../compare/v1.1.0...v1.2.0`) point at
   tags that exist. A 404 on the link whose only job is to prove the release
   happened is its own small scandal.
6. **The date** on an entry is near the date on its tag. *Near*, not equal —
   tagging and announcing are different acts, and a day or two between them is
   normal life, not a lie. The tolerance is three days, and `--date-tolerance`
   moves it.

## What it does not check

**It cannot tell you whether an entry is true.** "Fixed a race in the scheduler"
may be a lie, or may describe a commit that did the opposite, and this program
will never know. It checks that the *references* resolve — the hashes, the tags,
the links, the dates. It does not read English, and a changelog can be complete,
well-formed, fully verified by this tool and still a work of fiction.

That is the honest shape of the thing: it makes the falsifiable parts falsifiable
and leaves the rest to a human with the diff open.

Three more limits worth knowing before you trust it:

- **A bare hash has to contain a digit to be recognised.** `defaced` and
  `acceded` are seven letters long and made entirely of hex digits; they are
  also English words. So a hash written bare, with no digits in it, is missed —
  about one seven-character prefix in 700. Put it in backticks and it is always
  found. This is a deliberate trade: a checker that flags the word "defaced" in
  your prose is a checker you switch off, and then it protects nothing at all.
- **On a shallow clone it checks nothing, and says so.** CI commonly clones with
  `--depth 1` and no tags, and on such a checkout every old commit looks
  invented. Failing the build there would be crying wolf. It warns, exits 0, and
  prints how many claims went unverified — `--strict` makes it fail instead.
- **It checks against HEAD**, so on a feature branch a commit that only exists
  on `main` is reported as missing. That is correct, but it means the tool
  belongs in CI on the branch you release from.

## Prior art, and why this is not it

There are several Keep-a-Changelog linters. I looked, because a tool that already
exists is rubbish worth writing.

[`remark-common-changelog`](https://github.com/vweevers/remark-common-changelog),
[`parse-a-changelog`](https://github.com/cyberark/parse-a-changelog),
[`kacl`](https://github.com/brightcove/kacl) and the various
[changelog-validator](https://github.com/marketplace/actions/changelog-validator)
actions all check the **shape** of the markdown: is there a top-level heading,
are the versions semver, are the groups called `Added`/`Fixed`, is the date
`YYYY-MM-DD`, are the releases sorted latest-first by semver.

Not one of them asks git anything.

`remark-common-changelog` is the closest, and it is worth being precise about,
because it does shell out to `git tag`. It uses those tags to *generate* content
in fix mode — and in lint mode it deliberately does not use them at all. The
comment in its source says why:

> `// NOTE: tags cannot be used in lint mode because CI like GitHub Actions`
> `// commonly uses shallow git checkouts without tags.`

Which is a fair reason to avoid the check, and it is the check. None of these
tools verifies a commit hash against the history; none of them notices a tag
with no entry; none of them would have caught the rebase. They verify that a
changelog is well-formed. This verifies that it is **true**, and it handles the
shallow-clone problem by warning instead of by looking away.

Sorting the versions by semver, as those linters do, is also not the same as
check 4 here. Semver order is what the file *says*; tag order is what *happened*.
The interesting bug is exactly when they disagree.

## Install

<!-- readme-check: skip=would-install -->
```console
$ pip install git+https://github.com/Wasserpuncher/changelog-check
$ changelog-check                        # checks ./CHANGELOG.md
$ changelog-check docs/CHANGES.md --strict
$ changelog-check --date-tolerance 7
```

Python 3.10+, no dependencies. It shells out to `git`, which is the point: a
reimplementation of ancestry in Python would be a *second opinion*, and the
value here is giving the **same** answer the reader gets when they type
`git show`.

Exit 1 on a violation, so it belongs in CI.

## Verified

```console
$ python -m pytest -q
50 passed
```

Every test builds a **real git repository** in a temporary directory — `git
init`, real commits, real tags, and in one case a real rebase — and asks the
real git what it thinks. Nothing is mocked, and that is not a stylistic
preference. The bug this tool exists to catch is a behaviour of git itself; a
fake git would be written from my understanding of git, which is precisely the
understanding that was wrong in the first place. It would agree with me, the
tests would pass, and the tool would still be broken.

**The rebase is pinned as a test**, and it asserts both halves:

- the tool reports the orphaned hash, **and**
- `git cat-file -e` on the same hash, in the same repository, at the same
  moment, still returns success — proving the naive checker would have gone
  green.

The second assertion is the one that gives the first one teeth. Without it the
test would only prove that some checker somewhere returned False.

And the tests pin down what must *not* be flagged, which is the harder half:
the hex-looking English word, the hash inside a fenced example block, the
`[Unreleased]` heading with no tag, the `nightly` tag that is not a release, the
`v1.0.0...HEAD` compare link, and the release dated one day after its tag.
Catching lies is easy if you are willing to scream at the truth as well.

This is <!-- readme-check: 687 = cat changelogcheck/*.py | wc -l --> 687 lines of
Python, a good half of them comments explaining why the obvious check is the
wrong one.

## The changelog it was built for

Pointed at the file that started this — a hand-written changelog in TypeScript,
not markdown — the general parser finds the same 55 commit hashes that the
one-off script I wrote that night found with a bespoke regex, and confirms all 55
are now in the history. That is the only benchmark I trust here: it agrees with
the throwaway tool that caught the real bug, on the real file, without being told
anything about it.

## Use it in CI

There is a GitHub Action, so a build can check your CHANGELOG on every push. It
pins the tool at the moving `@v1` tag and defaults `path` to `CHANGELOG.md`.
Check out with `fetch-depth: 0` so the full history and tags are present.

```yaml
- uses: actions/checkout@v4
  with:
    fetch-depth: 0
- uses: Wasserpuncher/changelog-check@v1
  # with:
  #   path: CHANGELOG.md
  #   args: '--strict'
```

## License

MIT
