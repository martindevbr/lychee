# Lychee against Python, written by the same model

The same three tasks were given to fresh sessions of one model (Claude Haiku). Some sessions had to write Lychee, a language the model had never seen, knowing only the output of `lychee spec`. The others wrote Python 3 with the standard library, the language these models know best. All were told that total token use was being measured.

Each folder here holds the three programs exactly as one session left them. `lychee-0.2-a` and `lychee-0.2-b` used compiler version 0.2. The `lychee-0.3-*` folders used version 0.3, which accepts many forms from other languages and has a specification half the size.

## Tasks

1. **logs**: parse log lines such as `2026-01-05 ERROR db 350` into a record, rejecting malformed lines with a clear message; build a report with counts per level and count, total and average duration per component; return the three components with the highest average, ties broken by name. At least five tests.
2. **calc**: tokenize and parse arithmetic expressions with integers, variables, `+ - * /`, unary minus and parentheses into a tree; evaluate against a set of variables; report syntax errors with position, unknown variables and division by zero. At least six tests.
3. **kv**: an in-memory HTTP key-value store with `POST /set`, `GET /get`, `POST /delete`, `GET /keys` (sorted JSON array) and 404 for the rest, checked with real requests.

Rules for all: write each program in one go, run the tests, fix only what fails, count every run that reports an error or a failing test.

## Results

| Session | Session tokens | Tool calls | Failed runs | Tokens of the finished programs | All working |
|---|---|---|---|---|---|
| Lychee 0.2, a | 77,352 | 13 | 2 | 3,544 | yes |
| Lychee 0.2, b | 82,989 | 11 | 2 | 3,619 | yes |
| Lychee 0.3, a | 77,689 | 9 | 0 | 3,380 | yes |
| Lychee 0.3, b | 79,912 | 7 | 0 | 3,110 | yes |
| Lychee 0.3, c | 83,090 | 18 | 2 | 3,256 | yes |
| Python, a | 75,095 | 9 | 2 | 4,194 | yes |
| Python, b | 74,821 | 9 | 1 | 4,110 | yes |
| Python, c | 73,153 | 12 | 2 | 4,769 | yes |

Averages for the three runs of each current setup:

| | Lychee 0.3 | Python |
|---|---|---|
| Session tokens | 80,230 | 74,356 |
| Failed runs | 0.7 | 1.7 |
| Tokens of the finished programs | 3,249 | 4,358 |

## What went wrong in each session

- **Lychee 0.2, a.** Go-style `for condition { }` loops and `[]` as an empty list, both rejected at the time. Both are accepted since 0.3.
- **Lychee 0.2, b.** `return parse_primary(p)` inside a fallible function without `?`. Accepted since 0.3.
- **Lychee 0.3, a and b.** Nothing. All three programs passed on the first run.
- **Lychee 0.3, c.** Struct literals that left out fields, expecting zero values as in Go. The compiler now fills in zero or empty values. The second failed run was a server left running by the shell, unrelated to the language.
- **Python, a, b and c.** Four of the five failed runs were wrong expectations in the model's own tests. One was a route that answered 501 where 404 was required.

## Conclusions

1. **Programs in Lychee are about 25% shorter** in tokens than the Python ones (3,249 against 4,358 on average).
2. **Lychee 0.3 produced fewer failed runs than Python** in this sample (2 in three sessions, one of them caused by the language, against 5 in three sessions). Two of the three Lychee sessions were flawless.
3. **Session tokens are still about 8% higher for Lychee.** Halving the specification and removing the failed runs did not move this number. The reported total includes the fixed instructions of the agent harness, which are much larger than the programs, so it is a blunt instrument. The breakdown into cached and uncached input and output was not available, and without it the real cost in money cannot be computed.
4. Three runs per side is still a small sample. The differences in failed runs and in program size are consistent across runs. The difference in session tokens is small compared with the fixed part of the total.

## Second set of tasks

A second round used three new tasks with version 0.6 of the compiler, to check that the first results did not come from tuning the language to the first tasks. The folders are `set2-*`.

1. **orders**: parse a JSON list of orders, validate it, apply coupons implemented as a table of functions, total per customer, and write a sorted JSON report.
2. **maze**: shortest path in a text maze by breadth-first search, with the path drawn back into the maze, and errors for malformed mazes.
3. **board**: an HTTP JSON API for a task board with states modeled as an enumeration, including every error status.

| Session | Session tokens | Tool calls | Failed runs | Tokens of the finished programs | All working |
|---|---|---|---|---|---|
| Lychee 0.6, a | 91,375 | 13 | 2 | 3,696 | yes |
| Lychee 0.6, b | 85,310 | 9 | 0 | 3,474 | yes |
| Lychee 0.6, c | 85,376 | 11 | 0 | 3,565 | yes |
| Python, a | 79,547 | 12 | 1 | 4,839 | yes |
| Python, b | 74,206 | 8 | 1 | 3,765 | yes |

Of the two failed runs in Lychee session a, one came from the language: comparing a float with the int returned by `floor`. An int now becomes a float automatically where a float is expected. The other was a wrong expected string in the model's own test. Both Python failures were wrong expected values in the model's own tests.

The picture is the same as in the first set. Lychee programs are shorter (3,578 tokens on average against 4,302), two of three Lychee sessions had no failed run at all, and the session total reported by the harness is higher for Lychee (87,354 against 76,877 on average).

## Third set: function literals, generics, threads and the database (0.12)

Item 1.3 of the [roadmap](../../TODO.md) noted that no model had yet written function literals, generics, threads or database code in Lychee. On 21 December 2026 three fresh sessions of Claude Haiku, run as sub-agents of Claude Code on Windows, each got one task that needs those features, the output of `lychee spec` and the compiler 0.12, and nothing else. Every compiler call went through a script that logged it. There was no Python counterpart this time, so the set says how well the features are learned from the specification, not how Lychee compares. The programs are in `set3-lychee-0.12`.

1. **cache**: a generic least-recently-used cache `Lru[K, V]` with tests for int and str keys, eviction order and updates, using a function literal.
2. **threads**: word counts of eight generated documents, one thread per document, results through a channel, merged and checked.
3. **notes**: a command-line notes program on std/db with add, list, done, delete and search, clear errors with exit code 1, and tests on their own database file.

| Session | Session tokens | Tool calls | Compiler calls | Failed runs | Tokens of the finished program | Working |
|---|---|---|---|---|---|---|
| cache | 63,766 | 7 | 5 | 1 | 992 | yes |
| threads | 62,050 | 5 | 4 | 0 | 764 | yes |
| notes | 67,805 | 14 | 24 | 0 | 1,170 | yes |

Program tokens are counted with o200k_base, as in [../tokens](../tokens). Session tokens are the figure Claude Code reports for each sub-agent; that harness differs from the one of the first two sets, so they cannot be compared with them. Four of the 24 calls of the notes session exited with code 1 on purpose, to check its error messages; they are not counted as failures.

What the sessions ran into:

- **cache**: `?V` with `V = int` failed with `E014 optional of int is not supported`. The specification says optionals are not for int, float and bool, but the model wrote a generic `?V` and met the rule only when it used the cache with int values. It wrapped the value in a struct. Optional numbers would remove this (roadmap items 6.2 and 6.5).
- **threads**: no compiler error at all. The model never called `wait`, because the specification did not say what `spawn` returns; it now says that the result is an int.
- **notes**: no compiler error, but a bug the compiler cannot see. `db_update` given a struct with only `id` and `done` set wrote the empty `text` over the stored one. The model found it with a test. docs/MODULES.md now says that a struct writes every field.

## Whole sessions with hidden tests

[sessions/run.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/trials/sessions/run.py) runs whole sessions in both languages without the instructions of a larger harness and judges the programs with tests the session never saw. [sessions/results.jsonl](sessions/results.jsonl) has a row per session, [sessions/table.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/trials/sessions/table.py) summarizes them, and [MEASUREMENTS.md](../measurements/models.md#whole-sessions-of-a-model) explains the result. It corrects the session totals of the sets above. Each row keeps the compile errors of every failed try, with the line of the program; [sessions/tries.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/trials/sessions/tries.py) lists and counts them.

## Whole sessions with the skill (0.12)

[SKILLS/lychee](../../SKILLS/lychee) teaches an agent how to work with the language. On 21 December 2026 the five tasks of [sessions/run.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/trials/sessions/run.py), whose hidden tests the model does not see, were given to Claude Haiku with and without it, on the same compiler. Rows: [sessions/skill.jsonl](sessions/skill.jsonl). Averages, every task weighing the same:

| | Sessions | Pass every hidden test | Cost, US cents | Tokens written | Tokens read, new | from cache | Tool calls |
|---|---|---|---|---|---|---|---|
| Told to read `lychee spec` | 15 | 15 | 0.90 | 9,582 | 16,956 | 76,700 | 5.4 |
| SKILL.md in the prompt | 33 | 33 | 0.70 | 7,288 | 14,268 | 54,514 | 4.5 |
| One line that points to SKILL.md | 10 | 10 | 0.82 | 8,331 | 16,716 | 73,300 | 6.1 |

- **In the prompt it saves 21%** (15 to 27% in 95% of resamples of these sessions). Most comes from one task, `orders` (1.07 to 0.59 cents), where the model without the skill took JSON apart by hand; `todo` fell from 0.78 to 0.60, and `calc`, `report` and `api` by 8 to 14%, which is within the noise of single tasks.
- **Behind a pointer it saves 8%, which these few sessions do not tell from nothing**: fetching the skill costs a turn and its tokens.
- **It could not lower errors**: every program was right without it too.
- Python cost 0.31 cents in the earlier sessions of `results.jsonl`, so Lychee with the skill still costs more than twice as much.
- The text changed between rounds (`skill1`, `skill2`, `skill3 folder`, `skill4`). In `skill1` the example of a JSON service in servers.md was close to the task `api`; it was replaced before the later rounds. Three small rewordings came after the last round. A rule that quoted a wrong form of `catch` was copied by the model, so the skill shows only the right form.

## How to read this

- Session tokens are the single figure reported by the agent harness for each session.
- The programs were checked by the sessions' own tests and requests, and the Lychee ones are compiled again by this repository's CI with the current compiler.
- A sound comparison needs more tasks, more runs, hidden tests, several models and a cost computed from the separate usage fields. The protocol is described in [../RESEARCH.md](../RESEARCH.md).

## Cutting the cost of a session

On 21 December 2026 the sessions were measured step by step while the specification, the core library and the error messages changed: 144 sessions of Claude Haiku, three per task and setup. The two prompts now ask for the same things (before, only the one for Lychee named `check` and `test`), and the first group below is that change alone, with the specification of 0.12. Cost is relative to Python; in brackets, where 90 in 100 resamples of the sessions fall. Every program of either language passed every hidden test.

| Setup | First five tasks | Six new tasks |
|---|---|---|
| Equal prompts | 2.04 (1.85 to 2.28) | 2.09 (1.94 to 2.25) |
| plus "do not draft, write the file and run it" | 1.88 (1.66 to 2.15) | |
| plus a specification that starts from Go, `lines`, `is_digits` | 1.66 (1.50 to 1.87) | |
| plus the sections on http and json, helpers that exit | 1.50 (1.37 to 1.69) | |
| merged with 0.13 | 1.49 (1.33 to 1.68) | 1.96 (1.84 to 2.08) |

- **The gain on the first five tasks does not carry over.** The new tasks ([more.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/trials/sessions/more.py)) were written before anything was measured on them; there the intervals before and after overlap. Part of the first gain comes from examples in the specification that resemble those tasks: JSON kept in a file, a small server.
- **The difference is reasoning, not program text.** On the first five tasks a Lychee session reasons 5,559 tokens against 1,931 and the programs are 906 against 868. The summaries of the hidden reasoning show the model composing the program there before writing it. After the changes: 3,700 tokens of reasoning, and programs 12% shorter than Python's.
- **Compile errors are rare** (in 6 of the last 33 sessions), so more accepted syntax saves little.
- **Lychee was cheaper in one task**, the HTTP API (0.83, and 0.72 in the setup before), where Python needs much more code. A longer program (`vm`, 1.64) or fixing an existing one (`fix`, 1.93) did not make it cheaper.

The rows are in [results-first.jsonl](sessions/results-first.jsonl) and [results-second.jsonl](sessions/results-second.jsonl); [table.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/trials/sessions/table.py) gives the tables, [where.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/trials/sessions/where.py) where the tokens go. Go-style `range` loops and a better error for an unfinished `${` came out of the last group and were not measured.

## Changing an existing program

On 22 December 2026 the question was whether the ratio turns around when the cost of reading and of breaking a program that exists dominates. [projects/depot](projects/depot) is the back office of a rental shop, written twice with the same ten files, functions, commands, README and tests: 1,240 lines in Lychee, 1,290 in Python (standard library, type hints, pytest). 400 random scripts of commands get the same answers from both. Four [tasks](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/trials/projects/tasks.py) change it: a feature across six files, three bugs known by their symptoms, amounts that get a currency everywhere, and prices that depend on the day. Hidden [checks](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/trials/projects/judge.py) look at what is new and, with 24 random scripts and an old data file, at 44 kinds of answers that must not change. The prompts have the same words; the one for Lychee names `lychee summary`.

76 sessions, 64 of Claude Haiku ($4.36 at list prices) and 12 of Claude Sonnet ($2.90). Lychee relative to Python, every task weighing the same; in brackets, where 90 in 100 resamples fall:

| | Sessions, Lychee and Python | Cost | Tokens written |
|---|---|---|---|
| Haiku, 0.14.0 | 16 and 24 | 1.57 (1.16 to 2.16) | 1.22 (1.12 to 1.33) |
| Haiku, after the changes below | 16 and 24 | 1.37 (0.99 to 1.86) | 1.20 (1.11 to 1.29) |
| Haiku, with the skill as well | 8 and 24 | 1.64 (1.20 to 2.20) | 1.23 (1.14 to 1.33) |
| Sonnet, after the changes | 6 and 6 | 1.13 | 1.11 |

Sonnet has one or two sessions per task, too few for an interval; Lychee cost more in each of the six pairs, by 4 to 18%.

- **Lychee does not win here either.** The gap is smaller than in small programs (1.5 to 2 times), but it does not turn around.
- **No session broke anything that worked**, in either language: 0 of 76 had a regression, and the tests of the project passed in all. The advantage expected from a compiler that checks everything had nothing to catch at this size.
- **What is new was wrong as often**: 6 of 46 Lychee sessions and 4 of 30 Python sessions missed a hidden check, all of them in the currency task.
- **The larger model needs less help.** Sonnet reasons little in either language, so what remains of the gap is mostly the specification, about 3,000 to 6,000 tokens per session.
- **`lychee summary` was hardly used.** At this size a session reads nearly all of the source, about 14,000 tokens in both languages.
- **The skill saved nothing** on top of the present specification.
- Cost has a wider spread than tokens because some sessions of the currency task grew past 100,000 tokens of context, where every further turn became much dearer.

The transcripts led to map literals, `error_of(call)` for tests of failures, `for k, v in` over the result of a call, and clearer fixes. Errors of the compiler fell from 4.3 to 1.9 per session; the tokens did not change. After the last measurement `[]` was accepted where an optional list is expected.

Three hidden checks were loosened after the first sessions, for both languages, because the task text could be read in two ways; all sessions were judged again with the final checks. The rows are in [results-haiku.jsonl](projects/results-haiku.jsonl) and [results-sonnet.jsonl](projects/results-sonnet.jsonl).
