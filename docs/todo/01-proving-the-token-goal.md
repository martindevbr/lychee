# 1. Proving the token goal

## 1.1 Sessions cheaper than in Python (P1, M)

**In short:** the central promise of the project is that a model spends fewer tokens in Lychee than in any other language, and measurements say that it does not yet.

**Now** (after 0.14): not met anywhere it was measured. With equal prompts and Claude Haiku a session costs 1.5 times one in Python on five small tasks, 2.0 times on six others, and 1.4 to 1.6 times when it changes a program of 1,240 lines; with Sonnet about 1.13 times. Correctness is the same. What is left is reasoning about a language the model was not trained on, which the language itself hardly changes.

**What errors have to do with it: little.** On 23 December 2026 the 209 recorded sessions in Lychee (689 calls of the compiler) were replayed with that day's compiler, without a model ([replay.py](../trials/sessions/replay.py)). Answers with errors, and all that the model wrote and read because of them, were 3.9% of the price of the sessions; runs that ended with a failing test another 3.9%. Of the 70 answers with errors 10 would be programs that work with 0.27, and 22 with the forms that came after it: 1.1% of the price. In the first five tasks with Claude Haiku a session wrote 8,042 tokens, 5,559 of them reasoning, against 4,342 and 1,931 in Python; the program itself was as short (906 against 868). So better messages and more accepted forms cannot reach the goal. What can: less to think about before the first line is written (the specification, an example that fits the task, a library that does the work), and only trials with models can tell. A replay cannot say what the model would have done after another answer.

**What is missing.** Every trial costs money, so the owner starts them. The harness is ready ([docs/trials/sessions/run.py](../trials/sessions/run.py): fresh sessions, hidden tests, equal prompts):

- Tasks where a library does the work: a site with accounts on PostgreSQL, a service that calls a model, a report by mail. There Python pays for its packages in tokens too. This is where Lychee can win, and it waits for [the libraries](../LIBRARIES.md).
- Threads, generics and std/db: one round exists ([docs/trials](../trials/README.md#third-set-function-literals-generics-threads-and-the-database-012)), with one session per task and no Python beside it.
- A session with the tools of `lychee mcp` against one with the command line.
- A program too large to read whole.

For each change of the specification, compare the first-try success and the cost of whole sessions, keep the cheapest version that does not lower success, and publish the result whichever way it goes.
