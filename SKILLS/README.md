# Skill for AI agents

[lychee/](lychee) teaches an AI agent to work with Lychee, in the open [Agent Skills](https://agentskills.io) format: plain Markdown, nothing from one vendor, no tools beyond a shell with `lychee`. The agent sees the description at the start, loads [SKILL.md](lychee/SKILL.md) (about 900 tokens) when a task is about Lychee, and opens the other files only when it needs them. The language itself is not repeated there: the skill sends the agent to `lychee spec`, which always fits the installed version.

## Install

Copy the folder `lychee` whole into the skills folder of the agent:

| Agent | In one project | For every project |
|---|---|---|
| [Claude Code](https://code.claude.com/docs/en/skills) | `.claude/skills/lychee/` | `~/.claude/skills/lychee/` |
| [Codex](https://learn.chatgpt.com/docs/build-skills) | `.agents/skills/lychee/` | `~/.agents/skills/lychee/` |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `.agents/skills/lychee/` or `.gemini/skills/lychee/` | `~/.agents/skills/lychee/` or `~/.gemini/skills/lychee/` |
| [Cursor](https://cursor.com/docs/skills) | `.cursor/skills/lychee/` | see its documentation |

For example, from a clone of this repository, for one project of Codex, Gemini CLI and others that read `.agents`:

```
mkdir -p myproject/.agents/skills
cp -r SKILLS/lychee myproject/.agents/skills/
```

**Any other agent that reads files.** Put the folder anywhere in the project and one line in the file of instructions the agent reads, such as `AGENTS.md`:

```
For Lychee code (.lych), read skills/lychee/SKILL.md first and follow it.
```

**A chat model without tools.** Paste [SKILL.md](lychee/SKILL.md) and [SPEC.md](../SPEC.md), which is what `lychee spec` prints, before the request; add [servers.md](lychee/servers.md) or [programs.md](lychee/programs.md) when the task is of that kind. Then run what it writes and paste back the errors with their `fix:`.

## Changing it

`python tests/tools/check_skill.py` compiles and runs every program in the skill, and checks the commands, the links and the size of each file. `docs/trials/sessions/run.py --skill prompt` measures whole sessions with it.
