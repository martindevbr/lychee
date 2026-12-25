## 13. Context by budget and edits by name

**The problem.** An agent that changes a program reads whole files to find the few definitions it needs, quotes old text to say where a change goes, and spends a round trip on each edit and one more on the test. In the 40 recorded sessions of Claude Haiku that changed the depot program ([trials](../trials/README.md#changing-an-existing-program)), a session made 10.4 text edits that wrote 2,666 tokens, of which about half were paths and quoted old text, and read 6 times from source.

**What exists.** None of the parts is new.

| | What it has | What it lacks for this |
|---|---|---|
| Language servers (LSP) | exact references and renaming | asked by line and column, answers in JSON with ranges, no budget |
| aider's repository map | signatures ranked by a graph of the program, cut at a budget | chosen for a conversation, not for the change of one function; names matched as text |
| Tools on tree-sitter, Serena | `find_symbol`, `replace_symbol_body`, `insert_after_symbol`, `rename_symbol` over a language server | several calls for one change, one description each; the answer is not the compiler's |
| `apply_patch` of Codex | several edits in one request, `@@` names the function around a hunk | text only: nothing checks the result |

What is put together here: the request names definitions by writing them, several edits are one request that happens whole or not at all, and the compiler that will build the program resolves the names and answers for the result.

**The number that decides**, fixed before the build: tokens written for real changes, against the shortest of the formats above (a patch), and the price of a whole session. Given up if the edits are not a quarter shorter than a patch, or if the whole saves less than 5% of the price of a session that changes a program.

### What was built

`lychee context NAME... --tokens 800` and `lychee edit` ([EDITING.md](../EDITING.md)) on the command line. The code is `compiler/ask`: definitions are found by their tokens, so a program with errors can be read and repaired; renaming and the answer come from the checker, for every program that has a changed file or uses a name whose signature changed.

An edit never loses what it was not asked to change: each file must parse afterwards, every definition that no step named must be there byte for byte, line ends stay, and a file changed by somebody else meanwhile is left alone. Files are written beside and renamed. Before the first of them the whole edit is written into one file, `.lychee-edit`, and removed after the last: when a power failure or a kill comes between two files, the next `lychee edit` in that directory finishes the edit, unless one of the files was changed since or is not a program below that directory. An error while writing puts all of them back.

### Recorded sessions

The 40 sessions of Haiku with the depot, their edits replayed. The price is in tokens written, as in [the note on errors](../todo/01-proving-the-token-goal.md): 1 for a token written, 0.4 read new, 0.02 read again from the cache in every later message. A session costs 100,308.

| | Recorded | By name | Part of the session |
|---|---|---|---|
| edits and their answers | 5,553 | 2,475 | 3.1% |
| messages that only run the tests after an edit | 3,442 | 0 | 3.4% |
| several messages of edits in a row, sent as one | 3,709 | 0 | 3.7% |
| source read | 12,690 | 3,574 | 9.1% |

- **The first line is what the format saves.** The second is saved when the edit runs the tests; a shell that joins two commands does the same.
- **The third is an upper bound**: whether a model sends all changes at once is its habit, not the protocol's. Other editing tools can be called several times in one message too.
- **The last is an upper bound as well**: it takes for granted that the signatures and the README are enough to know which definitions to change, and that nothing else is read.
- So 6% is likely, 19% the most. The long paths of the recorded edits were not counted. Teaching costs 211 tokens in the skill's page on projects, or 398 for `lychee spec edit`: 0.3% of such a session. As tools of `lychee mcp`, in the place of `summary` and `check`, they cost 134 tokens more in every session, about 0.4% of a small one, where there is nothing to edit and nothing to gain: the 165 sessions that wrote a new program spent about 1% on text edits and reading source. So the list of tools stays as it was.
- **It does not reach the goal.** In these tasks Lychee cost 1.37 to 1.64 times as much as Python, which would take a saving of 27 to 39%. And nothing here is a property of the language: a tool of this kind could be made for Python.

### Real changes

Random commits that change .lych files, each sent as one request to `lychee edit` over the tree before it: 40 of BlueScreen, a program of 275 files, and 25 of this repository. In all 65 the result had the definitions of the commit. (The replay found two errors in the first form of the command, which are repaired: places of several changes that depended on each other, and a definition under `@file` that was looked for in other files.) Averages for one commit, in tokens:

| | BlueScreen | Lychee |
|---|---|---|
| definitions changed | 18 | 10 |
| read: the files whole | 12,550 | 23,464 |
| read: only the changed definitions, by somebody who knows their lines | 5,024 | 3,702 |
| read: `lychee context` for them | 3,677 | 2,646 |
| text edits, as small as they can be | 4,380 | 2,189 |
| one patch in the format of Codex | 3,359 | 1,771 |
| the request by name | 2,630 | 1,664 |

- Against text edits the request is 40% and 24% shorter, against a patch 22% and 6%. **The value fixed at the start, a quarter shorter than a patch, is missed.** For an agent that already sends patches the format alone is no reason to change; the check, the tests and the renaming in the same call are.
- `context` at 800 tokens showed 75% of the names of the program that the changed definitions use in BlueScreen and 61% in this repository; reading the whole file shows 30% and 33% (60 commits each, with a model of the command in Python). It names few of the *other* definitions that the same commit changed, 6 to 8%: it helps to change what was found, not to find it. For that `lychee summary` stays.

### Decision

The price of a session falls by more than the 5% asked for, mostly by saved messages; the format alone does not win as clearly as hoped. The two commands stay because they cost nothing where they are not used; `lychee mcp` does not offer them. Whether a model uses them well, and sends its changes together, needs a trial with a model, which costs money and waits for the owner.
