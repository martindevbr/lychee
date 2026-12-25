# Using Lychee with an AI agent

Give the agent the specification and the compiler. With a coding agent that can run commands, one instruction is enough:

```
Run `lychee spec` and read it. Write the program in Lychee, then use
`lychee test` and `lychee run` until it works. Apply the "fix:" text of each error.
```

`lychee mcp` gives the same as tools, over the Model Context Protocol: `spec`, `summary`, `check` (which can apply the mechanical fixes itself), `test` (all tests or some, with the lines they leave out) and `run`, with a time limit and long output cut in the middle. In Claude Code:

```
claude mcp add lychee -- lychee mcp
```

Other clients take the command `lychee` with the argument `mcp`. The tools run the programs with your rights, so let the client ask before `run` and `test` where you do not trust the code.

An agent with a shell can also read and change a larger program by name, with `lychee context` and `lychee edit`: [EDITING.md](EDITING.md). And with `lychee dev main.lych` running beside it, each of its edits is built at once; `lychee dev --wait main.lych` gives the errors or exit code 0: [DEV.md](DEV.md). They are not among the tools, whose list every session pays for. What they save in recorded sessions and in real changes, and what they do not, is in [the research notes](research/13-context-and-edits-by-name.md).

For a chat model without tools, paste the content of [SPEC.md](../SPEC.md) before the request.

A project made with `lychee new` already has this instruction in `AGENTS.md`, a `CLAUDE.md` that points to it and an `.mcp.json` for the tools, so an agent opened in that directory needs no setup. [llms.txt](../llms.txt) lists the documents for tools that read that format.

## The skill

[SKILLS/lychee](../SKILLS/lychee) is a skill in the open Agent Skills format: one page that is enough for small programs, and tested patterns for tools, data, services, websites, threads, numbers and chips, read when a task needs them. [SKILLS/README.md](../SKILLS/README.md) says how to install it. With the skill of version 0.12 in the prompt, a session of Claude Haiku cost 21% less; the present one was not measured with a model ([trials](trials/README.md)).
