# Paxel against Python, written by the same model

One experiment, run once. The same three tasks were given to two fresh sessions of the same model (Claude Haiku). One session had to write Paxel, a language it had never seen, knowing only the output of `paxel spec`. The other wrote Python 3 with the standard library, a language it knows very well. Both were told that total token use was being measured.

The files in `paxel/`, `paxel-rerun/` and `python/` are the programs exactly as the sessions left them.

## Tasks

1. **logs**: parse log lines such as `2026-01-05 ERROR db 350` into a record, rejecting malformed lines with a clear message; build a report with counts per level and count, total and average duration per component; return the three components with the highest average, ties broken by name. At least five tests.
2. **calc**: tokenize and parse arithmetic expressions with integers, variables, `+ - * /`, unary minus and parentheses into a tree; evaluate against a set of variables; report syntax errors with position, unknown variables and division by zero. At least six tests.
3. **kv**: an in-memory HTTP key-value store with `POST /set`, `GET /get`, `POST /delete`, `GET /keys` (sorted JSON array) and 404 for the rest, checked with real requests.

Rules for both: write each program in one go, run the tests, fix only what fails, count every run that reports an error or a failing test.

## Results

| | Paxel, first run | Paxel, second run | Python |
|---|---|---|---|
| Tokens spent by the whole session | 77,352 | 82,989 | 75,095 |
| Tool calls | 13 | 11 | 9 |
| Runs that reported an error or a failing test | 2 | 2 | 2 |
| Tokens of the three finished programs | 3,544 | 3,619 | 4,194 |
| Lines of the three finished programs | 393 | 481 | 514 |
| All three programs working | yes | yes | yes |

The second Paxel run used a newer compiler, after the problems of the first run had been fixed, with a fresh session and the same instructions.

What went wrong in each session:

- **Paxel, first run.** In `calc`, the model wrote Go-style `for condition { }` loops and passed `[]` as an empty list, which the language did not accept. Both are accepted or explained now: `[]` takes its type from the context, and the error for the loop names `while`.
- **Paxel, second run.** Neither problem came back. A different one appeared: `return parse_primary(p)` inside a fallible function, without the `?`. The compiler now treats that form as passing the error up.
- **Python.** Two failing runs caused by wrong expectations in the model's own tests, not by the language.

## Conclusion

Paxel did not come out cheaper than Python in total session tokens. The three sessions are within about 10% of each other, which is inside the variation expected between runs. The finished Paxel programs are 14% to 16% shorter in tokens, and that saving is consumed by reading the specification (about 3,100 tokens, re-read on every step of the session) and by one or two extra steps.

## How to read this

- It is a single run per column. Model output varies from run to run, so small differences mean nothing.
- Session tokens include everything the model read and wrote: instructions, the specification, its own code, tool output and every retry.
- Python is the language these models know best. The fair summary is that a language the model met five minutes earlier landed in the same cost range, with shorter programs.
- The programs were checked by the sessions' own tests and requests, and the Paxel ones were run again afterwards with the current compiler.
