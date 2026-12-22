# 17. Documentation and community

## 17.1 Website, tutorial and playground (P2, M)

**In short:** documentation lives only in the repository. There is no website, no tutorial for people, and no way to try the language without installing it.

**Underneath:**
- A static site generated from `SPEC.md`, `docs/REFERENCE.md` and the module docs.
- A tutorial that builds one small app step by step.
- A playground: a server that compiles and runs code in a sandbox, or a browser version once WebAssembly exists (item 10.3).

**Status:** the site and the playground are done: https://martindevbr.github.io/lychee/, made from the repository by `site/build.py` and published on every push. The playground runs the real compiler as WebAssembly with an interpreter of the intermediate form ([docs/PLAYGROUND.md](../PLAYGROUND.md)). Still missing: the tutorial that builds one app step by step, and a search over the documentation.

## 17.2 Contributing and governance (P3, S)

**In short:** there is no guide for people who want to help, no issue templates and no stated rules for changes to the language.

**Underneath:**
- `CONTRIBUTING.md` with how to build, test and propose changes.
- Issue and pull request templates.
- A short process for language changes that requires a measurement (tokens, first-try success, speed) for each change, as the project already does internally.

---
