# Branches

Two branches live for ever; all others are short, have one purpose, and go when they are merged.

| Branch | What is in it | Starts from | Ends in |
|---|---|---|---|
| `main` | The latest release, and nothing that is not released. The website is built from it | | |
| `develop` | The next version: finished work that passed every test | | |
| `feature/NAME` | Something new in the language, the library or the tools | `develop` | `develop` |
| `perf/NAME` | The same results in less time or memory, with the measurements | `develop` | `develop` |
| `fix/NAME` | A repair that can wait for the next version | `develop` | `develop` |
| `docs/NAME`, `site/NAME` | Documents and the skill; the website | `develop` | `develop` |
| `infra/NAME` | Workflows, build and test tools | `develop` | `develop` |
| `release/X.Y.Z` | A version being made ready: number, notes, last repairs | `develop` | `main` and `develop` |
| `hotfix/X.Y.Z` | A repair that users need now: wrong results, damaged data, security | `main` | `main` and `develop` |

```
main      ──●───────────────────────●──────────●──   each point is a release with its tag
             \                     / \        / \
hotfix/       \                   /   ●──────●   \
release/       \             ●───●                \
develop    ─────●───●───●───/─────────●────────────●──
                 \     /   /
feature/          ●───●   /
perf/              ●─────●
```

## Rules

1. **Names** are short and in English, with hyphens: `perf/loop-copies`, `fix/sort-by-byte`.
2. **A branch does one thing.** A repair found on the way gets a `fix/` of its own, so that it can go out without the rest.
3. **Into `develop`** goes what has its tests, its page and its line under `Unreleased` in [CHANGELOG.md](../CHANGELOG.md). It is merged with a commit of its own (`git merge --no-ff`), whose message says what is new.
4. **Into `main`** goes only a commit of `release/` or `hotfix/` on which every job of CI passed, and exactly that commit gets the tag `vX.Y.Z`. One exception: when `develop` differs from `main` in nothing but the website, documents and the skill, it may go to `main` between releases, without a tag, after CI passed.
5. **Numbers:** new things raise the second number, repairs alone the third. Before 1.0 a version may change the language; the notes say so first.
6. **After a release** `develop` takes `main` in, and `tools/seed.json` names the new release, which builds the compiler from then on.
7. **Nothing is rewritten** on `main` and `develop`: no forced pushes.

## What runs where

| Pushed or opened | Tests on every system | Website |
|---|---|---|
| Pull request | yes | no |
| `develop`, `release/`, `hotfix/` | yes | no |
| `main` | yes | published |
| Tag `v*` | the release, built and proved again | no |
| The others | no: run what you changed ([TESTING.md](TESTING.md)), or open a draft pull request | no |

## From an idea to a release

```
git switch develop && git pull
git switch -c feature/pop                 work, test, commit
git push -u origin feature/pop            open a pull request to develop

git switch -c release/0.31.0 develop      VERSION, CHANGELOG.md, TODO.md; push; wait for CI
git push origin release/0.31.0:main       the commit that passed, as it is
git tag v0.31.0 && git push origin v0.31.0
```
