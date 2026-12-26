# Testing

For agents and people who change this repository on a machine where others test too. The tool is `check` ([tools/check](../tools/check/README.md)); on the PC of the project it is `D:/lychee/target/check/bin/check.exe`, for every worktree:

```
check start --touched        what your change is about, on Windows and Linux: the usual run, about a minute
check start                  everything; or by name: check start db json --on linux
check wait 17 --for 300      17 is the number that start printed; returns at the first failure
check cancel 17              only for runs started from your worktree
```

`start` takes the files of your worktree as they are, committed or not, and returns at once: go on working. `wait` ends with 0 when all passed, 1 when something failed or was killed, 3 when it is not over yet: call it again. A name is a part of the names of tasks: `interp:db` is `tests/db.lych` in the checking interpreter, `chip:` all programs for the chip. `check plan` lists the tasks of this system.

- Do not start `interpreter.sh`, `chip.py`, `wasm.py` or a loop over the suites by hand: they would not be in the queue, and the memory of WSL is shared.
- To measure, take the machine first: `check quiet --for 10` returns when no task runs any more, and no new one starts for 10 minutes or until `check quiet --end`. It also says how much of the processors other programs use. Ask for as long as you need and no longer: everybody waits.
- FAILED is a fault. KILLED is a lack of time or memory, twice: look at what else runs (`check list`) and at the limit in `check.json`.
- Use `--touched`, or name what your change touches; a run without either is everything, and that is for the CI. `--touched` compares with the place where your branch left `develop` (`--since REVISION` for another) and prints what it leaves to the CI: tasks over 30 s, and changed files that no task is about. What gives the same on both systems, such as the suites of the compiler, it runs on Linux alone (`{linux}` before a file in `touch`); the CI runs them on both. A new step in `check.json` gets a `touch`, and a `mem` that was measured. A suite whose executable and files are those of one that passed, here or in another worktree, is not run again; the first line counts these apart. `--fresh` runs them all the same. "NOT run" names what you did not ask for. The CI runs every task with `--fresh`, shared out among machines with `--part K/N` by the seconds in `slow` of `check.json`: when one part takes much longer than the others, `lychee run tools/slow.lych LOG...` writes them anew from the logs of green runs. With `user_temp` a step runs a second time with the temporary directory of the user, as the release does: on GitHub that is disk C:, with other rights than D:. Where a tool does the same on both systems, Windows gets fewer rounds with the same seeds (`edit_check`, `fmt_check`). Steps with `named` run only by name, and once a day there (`long-tests.yml`): jobs_kill.
- The compiler is built first, from the released one, once for each state of `compiler/` and `std/`. The tool itself is built with the released compiler too, never with the one under test.
- A new file in `tests/` is found by itself. A new kind of test is a step in [check.json](../check.json), not in `ci.yml`; its `reads` has to name every file that it needs, since it gets no others ([README](../tools/check/README.md)). A task that fails only here, because a file is not there, lacks one in `reads`. When `interpreter.sh` changes, bring its steps there up to date; the run says so.
- Connections to 127.0.0.1 that take 1, 3 or 7 seconds on the Windows PC are not ours: on 22 December 2026 a program in Python alone (one thread accepts, sends a byte and closes; the other connects 150 times) needed 1,000 to 7,000 ms for 7 of its connections, and 300 to 8,000 for 76 in a later run, where the others take 1 ms. Those are the times after which Windows repeats a lost SYN (1, 2, 4 s), and 300 ms is that for data. Such a phase also ends connections: after 19 seconds in which no byte of a request arrived, Windows resets it (`ConnectionResetError 10054`), seen the same day in the program in Python and in `web_threads.py`, which then repeats the run and says so.
  It comes and goes: minutes later the same program had none, and so did the tests. The cause is not known. Run that program first when a network test is slow or says "cannot connect" there; Linux did not show it.

## Random programs

`tests/tools/fuzz_loops.lych`, `fuzz_refs.lych`, `fuzz_floats.lych` and the others look at one thing each. `fuzz_programs.py` writes whole programs that mix them: several files, two packages with the same names, enums, generics, errors, function values, JSON and other modules, and in every second program threads. Each runs natively, without the optimizer, without one pass, as `lychee run` builds it, as WebAssembly, on both chips when it has no threads, and on Linux in the checking interpreter and for ARM64: all must print the same, and nothing may leak.

```
python tests/tools/fuzz_programs.py --seconds 600 --all     as many as fit, from a seed of its own
python tests/tools/fuzz_programs.py --seed 4711 --programs 1   that one again
python tests/tools/fuzz_programs.py --plant                 errors put in on purpose, and how many programs find each
```

A program that fails is made small first, in `target/fuzz_programs/SEED/`: usually 20 lines that `lychee test main.lych` runs. After a change of the compiler, some minutes of it are worth more than most suites; the CI runs the same programs every time. What the language gains goes into `programs_gen.py` (statements, definitions, threads), `programs_more.py` (channels, errors through function values, `nan`) or `programs_values.py` (expressions). A mistake in the library is the same in every way of running: only a program that looks at its own result finds it.

## Applications

`tests/apps` has three programs of the size that users write: a spreadsheet (`calc`), a scripting language (`script`) and a text search with threads (`search`). `python tests/apps/check_apps.py target/release/lychee` gives each and a second version of it in Python the same random input. They show what the small tests do not: how messages read to somebody who is busy with something else.
