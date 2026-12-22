# 1. Proving the token goal

## 1.1 Sessions cheaper than in Python (P1, M)

**In short:** the central promise of the project is that a model spends fewer tokens in Lychee than in any other language, and measurements say that it does not yet.

**Now** (after 0.14): not met anywhere it was measured. With equal prompts and Claude Haiku a session costs 1.5 times one in Python on five small tasks, 2.0 times on six others, and 1.4 to 1.6 times when it changes a program of 1,240 lines; with Sonnet about 1.13 times. Correctness is the same. What is left is reasoning about a language the model was not trained on, which the language itself hardly changes.

**What is missing.** Every trial costs money, so the owner starts them. The harness is ready ([docs/trials/sessions/run.py](../trials/sessions/run.py): fresh sessions, hidden tests, equal prompts):

- Tasks where a library does the work: a site with accounts on PostgreSQL, a service that calls a model, a report by mail. There Python pays for its packages in tokens too. This is where Lychee can win, and it waits for [the libraries](../LIBRARIES.md).
- Threads, generics and std/db: one round exists ([docs/trials](../trials/README.md#third-set-function-literals-generics-threads-and-the-database-012)), with one session per task and no Python beside it.
- A session with the tools of `lychee mcp` against one with the command line.
- A program too large to read whole.

For each change of the specification, compare the first-try success and the cost of whole sessions, keep the cheapest version that does not lower success, and publish the result whichever way it goes.
