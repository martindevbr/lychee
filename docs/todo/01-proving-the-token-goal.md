# 1. Proving the token goal

## 1.1 Sessions cheaper than in Python (P1, M)

**In short:** the central promise of the project is that a model spends fewer tokens in Lychee than in any other language, and measurements say that it does not yet.

**Now** (0.14): with equal prompts a session costs 1.5 times one in Python on five tasks and 2.0 times on six new ones; the goal is not met. What is left is reasoning about a language the model was not trained on. Next: larger projects, where `lychee summary` is 5 to 21% of the source, larger models, and the skill together with the new specification.

**How:**
- [docs/trials/sessions/run.py](../trials/sessions/run.py) runs fresh sessions with hidden tests and equal prompts; the numbers are in [the measurements](../measurements/models.md).
- Use several models, longer tasks and work on existing code.
- For each change of the specification, compare the first-try success and the cost of whole sessions, and keep the cheapest version that does not lower success.
- Publish the result in the Scoreboard whichever way it goes.

## 1.3 Trials of the new features by models (P1, S)

**In short:** no model has written closures, generics, threads or database code in Lychee yet.

**How:**
- Give fresh models tasks that need these features, for example a parallel crawler, a typed cache, or a web app with persistence.
- Log every error.
- Turn each common mistake into a better `fix:` hint or into accepted alternative syntax, as was already done for habits from other languages.

**Progress:** a first round on 0.12 ([docs/trials](../trials/README.md#third-set-function-literals-generics-threads-and-the-database-012)): three Haiku sessions wrote a generic cache with function literals, a program with threads and a channel, and a notes program on std/db. All three work, with one failed run in 33 compiler calls. What they hit: `?V` instantiated with int (E014, see item 6.2), the result of `spawn` not named in the specification (fixed), and `db_update` with a struct overwriting fields left empty (now documented in docs/MODULES.md). Still to do: more sessions per task, a Python counterpart, a web app with persistence.
