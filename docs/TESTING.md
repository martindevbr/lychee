# Testing

For agents and people who change this repository on a machine where others test too. The tool is `check` ([tools/check](../tools/check/README.md)); on the PC of the project it is `D:/lychee/target/check/bin/check.exe`, for every worktree:

```
check start                  everything, on Windows and Linux; or: check start db json --on linux
check wait 17 --for 300      17 is the number that start printed; returns at the first failure
check cancel 17
```

`start` takes the files of your worktree as they are, committed or not, and returns at once: go on working. `wait` ends with 0 when all passed, 1 when something failed or was killed, 3 when it is not over yet: call it again. A name is a part of the names of tasks: `interp:db` is `tests/db.lych` in the checking interpreter, `chip:` all programs for the chip. `check plan` lists the tasks of this system.

- Do not start `interpreter.sh`, `chip.py`, `wasm.py` or a loop over the suites by hand: they would not be in the queue, and the memory of WSL is shared.
- FAILED is a fault. KILLED is a lack of time or memory, twice: look at what else runs (`check list`) and at the limit in `check.json`.
- "NOT run" names what was left out. Before a push, `check start` without names. It does not have every step of `.github/workflows/ci.yml` yet: the random programs for WebAssembly and the chip, templates, examples, tutorial, `ws_frames.py`, `http_limits.py`, the installer and the editor client run only there.
- The compiler is built first, from the released one, once for each state of `compiler/` and `std/`. The tool itself is built with the released compiler too, never with the one under test.
- A new file in `tests/` is found by itself. A new kind of test is a step in [check.json](../check.json). When `interpreter.sh` changes, bring its steps there up to date; the run says so.
