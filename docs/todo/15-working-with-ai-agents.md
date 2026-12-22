# 15. Working with AI agents

## 15.1 Ready-made setup for coding agents (P1, S)

**In short:** the language is designed for AI agents, but an agent has to be told by hand where the specification is and how to run the compiler.

**Underneath:**
- A ready instruction file (`AGENTS.md`, `CLAUDE.md` and similar) that `lychee init` writes into a new project.
- An `llms.txt` on the website.
- An MCP server or plugin exposing `check`, `run`, `test` and `spec` as tools, with compact, structured output.

The fewer tokens it takes to get started, the better the session cost in item 1.1.

**Status:** partly done. `lychee new` writes `AGENTS.md` and a `CLAUDE.md` that points to it, and `llms.txt` is at the repository root. `lychee mcp` (0.13) serves `spec`, `summary`, `check`, `test` and `run` over the Model Context Protocol, and `lychee new` writes an `.mcp.json`. Still to do: measure a session with the tools against one with the command line (item 1.1).

## 15.2 Machine-readable diagnostics (P2, S)

**In short:** errors are lines of text. Agents and tools would read them more reliably as structured data.

**Underneath:** a `--json` flag for `check`, `test` and `run` that prints code, position, message and a structured fix (text to insert or replace). An agent could then apply fixes without spending a model call. This is the same data the language server already uses for quick fixes.

**Status:** done. `--json` lines carry `edits`, taken from the quick fixes of the language server (docs/REFERENCE.md, JSON diagnostics).

## 15.3 Project templates (P2, S)

**In short:** `lychee new site`, `lychee new api` or `lychee new cli` would give a model a working skeleton instead of writing one.

**Underneath:** templates embedded in the compiler, each tested in CI, each following the patterns that trials show models get right.

**Status:** done. `lychee new site|api|cli|worker <dir>`; CI checks and tests every template.

---
