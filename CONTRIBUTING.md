# Contributing

Lychee is small and young. Reports of programs that go wrong help as much as code.

## A fault

Send the program, as short as it goes, what `lychee version` prints, the system, and what you expected. A message of the compiler that led you, or your agent, the wrong way is a fault too.

## Building and testing

You need a released `lychee`; many of the tests still need Python 3:

```
lychee run tools/build.lych                     the compiler, to target/release/lychee
target/release/lychee test tests/json.lych      one file of tests
target/release/lychee fmt compiler std    the layout that CI asks for
```

[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) says which files to open for a change, and [AGENTS.md](AGENTS.md) which checks go with it. Pull requests run all of them on Windows and Linux.

## Branches

Start from `develop` and open the pull request to it: `feature/NAME`, `perf/NAME`, `fix/NAME`, `docs/NAME`, `site/NAME` or `infra/NAME`, one purpose each. `main` is always the latest release. [docs/BRANCHES.md](docs/BRANCHES.md) has the whole of it.

## What a change needs

- **A repair:** a test that fails without it.
- **A function of the library:** tests against something written by others where there is such a thing, its page in `docs/modules/`, and no more names than needed. Whatever reads data from outside has limits, ends in an error and is fuzzed.
- **A message:** a case, made with `tests/tools/add_check_case.py`.
- **The language, or `SPEC.md`:** a measurement. Every model pays for each word of the specification in every session, so say what the change saves in tokens, in failed runs or in time, and on which programs. [docs/trials](docs/trials/README.md) and [docs/tokens](docs/tokens) show how that was done before.
- **Speed:** the times before and after, taken in turns on a quiet machine.
- **A document:** short sentences, no advertising, and what does not work beside what does. `lychee run tests/tools/check_docs.lych` runs the programs and claims of the pages.

What is missing is listed in [TODO.md](TODO.md). For something large, open an issue first.

The license is MIT, for contributions too.
