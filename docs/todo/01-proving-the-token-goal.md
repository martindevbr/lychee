# 1. Proving the token goal

## 1.1 Measure a full agent session again on 0.10 (P1, M)

**Now** (0.14): with equal prompts a session costs 1.5 times one in Python on five tasks and 2.0 times on six new ones; the goal is not met. What is left is reasoning about a language the model was not trained on. Next: larger projects, where `lychee summary` is 5 to 21% of the source, larger models, and the skill together with the new specification.

**In short:** we do not know yet whether Lychee is cheaper for a model than Python. The last measurement said it was not.

**Underneath:** a model's cost is not only the program it writes. It also reads the specification, reads compiler errors, and rewrites code that failed. In version 0.9, Lychee programs were about 25% shorter than Python and failed less often. Even so, a whole agent session cost 8 to 11% more tokens, mostly because the model reads `SPEC.md` first. Version 0.10 grew `SPEC.md` from about 2,000 to 2,940 tokens. In exchange, closures and generics made the programs shorter (one report program went from 387 to 272 tokens, against 286 in Python).

**Why it matters:** this is the central promise of the project, and right now no measurement supports it.

**Progress** (0.13): measured with [docs/trials/sessions/run.py](../trials/sessions/run.py), five tasks with hidden tests and Claude Haiku. A session cost 3.3 times one in Python, and 2.7 times with the specification divided by module: the 8 to 11% above came from a harness whose own instructions hid the difference. All 30 Lychee programs were right. Still to do: larger models, longer tasks, work on existing code, and prompts that ask exactly the same of both languages.

**How:**
- Repeat the trials in `docs/trials` with the same tasks in Lychee and Python. Use several models, including small ones, and several runs per task.
- Count everything: input, output, errors read, and retries.
- Publish the result in the Scoreboard whichever way it goes.

## 1.2 Shrink what a model must read first (P1, M)

**Done** (0.14) for size: `lychee spec` is 2,375 tokens, with threads, packages, JSON of unknown shape and each module on demand.

**In short:** make the specification cheaper to read without making the model guess wrong.

**Underneath:** every token of `SPEC.md` is paid in every session. Three ideas could cut it:
- a short core specification, with module details loaded only when the program imports the module (`lychee summary std/x` already exists);
- examples that show several rules at once instead of one paragraph per rule;
- removing rules that the compiler can teach on the first error through its `fix:` hints.

**Progress** (0.13): `lychee spec` prints the language and the core library (3,150 tokens, from 4,450), and `lychee spec http` the section of a module. Sessions cost 16% less. Most of the remaining cost is reasoning and extra steps, not the text of the specification.

The skill in `SKILLS/lychee` lowers the cost by another 21% (0.90 to 0.70 US cents, against 0.31 in Python).

**How:** measure the first-try success rate and the total session tokens for each version of the specification, and keep the cheapest version that does not lower success.

## 1.3 Trials of the new features by models (P1, S)

**In short:** no model has written closures, generics, threads or database code in Lychee yet.

**How:**
- Give fresh models tasks that need these features, for example a parallel crawler, a typed cache, or a web app with persistence.
- Log every error.
- Turn each common mistake into a better `fix:` hint or into accepted alternative syntax, as was already done for habits from other languages.

**Progress:** a first round on 0.12 ([docs/trials](../trials/README.md#third-set-function-literals-generics-threads-and-the-database-012)): three Haiku sessions wrote a generic cache with function literals, a program with threads and a channel, and a notes program on std/db. All three work, with one failed run in 33 compiler calls. What they hit: `?V` instantiated with int (E014, see item 6.2), the result of `spawn` not named in the specification (fixed), and `db_update` with a struct overwriting fields left empty (now documented in docs/MODULES.md). Still to do: more sessions per task, a Python counterpart, a web app with persistence.

---
