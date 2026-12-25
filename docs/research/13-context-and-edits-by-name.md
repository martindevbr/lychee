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
