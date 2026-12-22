# 17. Documentation and community

## 17.2 Contributing and governance (P3, S)

**In short:** there is no guide for people who want to help. `CONTRIBUTING.md` with how to build, test and propose changes, templates for issues, and the rule that a change of the language comes with a measurement (tokens, first-try success, speed).

## 17.3 Documents that say less than there is (P2, S)

**In short:** agents read these pages and believe them. Found on 22 December 2026:

- [LIMITS.md](../LIMITS.md): "x86-64 only", "no microcontroller output"; "there is no `select` over several channels and no timeout on `recv`", "channels have no capacity limit" (all exist since 0.14); "open connections are not counted per address" (they are).
- [MEASUREMENTS.md](../MEASUREMENTS.md): "releases are still built from Rust"; "taken on one laptop" beside "one desktop".
- [STATUS.md](../STATUS.md): the roadmap at its end lists finished work, and packages "covered by the Rust tests".

A check that runs the claims that can be run, as `check_skill.py` does for the skill, would keep them true.
