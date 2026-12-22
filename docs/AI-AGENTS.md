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

For a chat model without tools, paste the content of [SPEC.md](../SPEC.md) before the request.

A project made with `lychee new` already has this instruction in `AGENTS.md`, a `CLAUDE.md` that points to it and an `.mcp.json` for the tools, so an agent opened in that directory needs no setup. [llms.txt](../llms.txt) lists the documents for tools that read that format.

## The skill

[SKILLS/lychee](../SKILLS/lychee) is a skill in the open Agent Skills format: the shortest way of working, what goes wrong, and tested patterns for tools, servers and websites. [SKILLS/README.md](../SKILLS/README.md) says how to install it. With it in the prompt, a session of Claude Haiku cost 21% less ([trials](trials/README.md)).
