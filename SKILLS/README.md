# Skill for AI agents

[lychee/](lychee) teaches an AI agent to write Lychee, in the open [Agent Skills](https://agentskills.io) format: plain Markdown, nothing from one vendor, no tools beyond a shell with `lychee`. The agent sees the description at the start and loads [SKILL.md](lychee/SKILL.md) (about 2,300 tokens) when a task is about Lychee. For a program on text, files and JSON that page takes the place of `lychee spec`; the other files are read when their subject comes up, and `lychee spec NAME`, which always fits the installed version, has the rest.

## Install

Copy the folder `lychee` whole into the skills folder of the agent:

| Agent | In one project | For every project | Checked |
|---|---|---|---|
| [Claude Code](https://code.claude.com/docs/en/skills) | `.claude/skills/lychee/` | `~/.claude/skills/lychee/` | 2.1 reads this folder; this skill was not tried in a session |
| [Codex](https://learn.chatgpt.com/docs/build-skills) | `.agents/skills/lychee/` | `~/.agents/skills/lychee/` | the program, 0.179, names this folder; not tried in a session |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `.agents/skills/lychee/` or `.gemini/skills/lychee/` | `~/.agents/skills/lychee/` or `~/.gemini/skills/lychee/` | no, from its documentation |
| [Cursor](https://cursor.com/docs/skills) | `.cursor/skills/lychee/` | see its documentation | no, from its documentation |

For example, from a clone of this repository, for one project of Codex, Gemini CLI and others that read `.agents`:

```
mkdir -p myproject/.agents/skills
cp -r SKILLS/lychee myproject/.agents/skills/
```

**Any other agent that reads files.** Put the folder anywhere in the project and one line in the file of instructions that the agent reads, such as `AGENTS.md`:

```
For Lychee code (.lych), read skills/lychee/SKILL.md first and follow it.
```

**A chat model without tools.** Paste [SKILL.md](lychee/SKILL.md) before the request, and the file of the folder that fits the task, such as [services.md](lychee/services.md). Then run what it writes and paste back the errors with their `fix:`.

## Changing it

- Every program in the skill is compiled and run on each change of the repository, and every command, function and link that the text names is looked up: `lychee run tests/tools/check_skill.lych`. The sentences about the language, and the messages of the compiler in [debugging.md](lychee/debugging.md), are tried by `lychee run tests/tools/check_docs.lych`: a new sentence of that kind gets a line in its `CLAIMS` or `MESSAGES`.
- Keep SKILL.md under the limit of `check_skill.lych`: every session pays for it.
- `docs/trials/sessions/run.py --skill prompt` measures whole sessions of a model with it, which costs money. The last trial, with the skill of 0.12, is in [docs/trials](../docs/trials/README.md#whole-sessions-with-the-skill-012); this one has not been measured with a model.
