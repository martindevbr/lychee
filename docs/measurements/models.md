# Models

## Programs written by models that had never seen the language

Two fresh agent sessions received only the output of `lychee spec` and the compiler, with the repository off limits. Each wrote three programs in one go and logged every error.

| Model | Programs | Lines | Builds that failed because of the language |
|---|---|---|---|
| Claude Haiku | word counter, bank ledger with 7 tests, HTTP todo server | 271 | 1 |
| Claude Sonnet | JSON parser, task scheduler with topological sort, HTTP notes server with file storage | 628 | 2 |

All six programs ended up working, and the servers were exercised with real requests. The three failures were a `?` applied to an optional, an ordering comparison between strings and a `catch` block used as a value. Each one led to a change in the compiler or the specification, described in [docs/AI-STUDY.md](../AI-STUDY.md). This is a small sample from one model family, and the same tasks were not run in other languages for comparison.

## The same tasks in Lychee and in Python

Three tasks (a log analyzer, an expression evaluator and an HTTP key-value store) were given to fresh sessions of the same model, some writing Lychee from the specification alone and some writing Python. Every session and every program is in [docs/trials](../trials). Averages of three sessions per side:

| | Lychee 0.3 | Python |
|---|---|---|
| Tokens of the finished programs | 3,249 | 4,358 |
| Runs that reported an error or a failing test | 0.7 | 1.7 |
| Sessions with no failed run at all | 2 of 3 | 0 of 3 |
| Session tokens reported by the agent harness | 80,230 | 74,356 |
| All programs working at the end | yes | yes |

The Lychee programs are about 25% shorter and needed fewer corrections, for a language the model met a minute earlier. **The total reported for the session is still about 8% higher for Lychee**, and halving the specification did not change it. That total includes the fixed instructions of the agent harness, which are far larger than the programs, and its breakdown into cached input, fresh input and output was not available, so the cost in money is unknown. Three sessions per side is a small sample. The protocol for a proper comparison is in [docs/RESEARCH.md](../RESEARCH.md).

## Whole sessions of a model

The totals of the trials above came from a harness whose own instructions were most of the number, so they hid the difference: they said 8 to 11% more than Python. Measured without them, the difference is much larger.

[docs/trials/sessions/run.py](../trials/sessions/run.py) starts a fresh session of Claude Haiku for each program, with a short system prompt and four tools, and takes the tokens and the cost from the usage that Claude Code reports. The program is then judged by tests that the session never saw. Five tasks (a log report, an expression calculator, orders in JSON, a to-do list in a file, an HTTP API), three sessions each per row, December 2026:

| | Python | Lychee, specification of 0.12 | Lychee, specification by module |
|---|---|---|---|
| Cost of a session, US cents, average | 0.31 | 1.02 | 0.86 |
| Smallest and largest | 0.16 to 0.46 | 0.51 to 1.72 | 0.49 to 1.39 |
| Against Python | 1 | 3.3 times | **2.7 times** |
| Tokens written, with reasoning | 3,944 | 9,658 | 8,954 |
| Tokens read, not from the cache | 4,946 | 20,388 | 16,156 |
| Tokens read from the cache | 16,741 | 133,896 | 85,609 |
| Tool calls | 2.9 | 7.5 | 6.3 |
| Tokens of the program with its tests | 802 | 1,224 | 1,148 |
| Programs that pass every hidden test | 14 of 15 | 15 of 15 | 15 of 15 |

**Later the same day** the prompts were made equal, and the specification, the core library and the messages were changed step by step ([every step](../trials/README.md)). With 144 more sessions, three per task and setup, and 90% intervals from resampling:

| | Five tasks above | Six new tasks, not used while changing things |
|---|---|---|
| Equal prompts, before the changes | 2.04 (1.85 to 2.28) | 2.09 (1.94 to 2.25) |
| After them | **1.49** (1.33 to 1.68) | **1.96** (1.84 to 2.08) |

The gain on the first five is partly tuning: the example of the specification resembles two of them. On the six new tasks there is no gain larger than the noise. Almost the whole difference to Python is reasoning, not reading or repairing: compile errors are rare. Every program in both languages passed every hidden test.

Limits of the first table: one small model, small programs, three sessions per task, and prompts that are not equal in one point: the one for Lychee names `lychee test`, so those programs carry test blocks and the Python ones do not. The Python program that failed is a session that ended without writing its file; the harness was being repaired at the time, and the cause was not established. Sessions with larger models, longer tasks and existing code are not measured.
