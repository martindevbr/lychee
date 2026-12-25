# check

Runs the tests of a project in the background, on one machine that several people or agents use at once. Written in [Lychee](https://github.com/martindevbr/lychee); it needs `git` and `tar`, and for Linux tasks on Windows, WSL.

- **One queue for the machine.** Runs of all worktrees, on Windows and in WSL, share one budget of memory and processors. A task starts only when what it needed before fits; what is not known counts as large. There is no daemon: a run is a process that writes its own file in the queue, and the others notice when it is gone.
- **Runs do not wait for you.** `check start` returns at once with a number. `check wait 17` returns at the first new failure, with the lines that matter and the path of the log.
- **A run has its own copy of the files**, as they were at the start, so you can go on editing.
- **Only what a change can reach runs.** A step names the files that its tasks read, and each task runs in a directory with these files and no others: a file that is missing in the list is missing for the program, so the list cannot be wrong in silence. A task whose files are all those of a run that passed is not run again.
- **`--touched` is the usual run for a change.** A step names in `touch` the files that it is about; the tasks of those that differ from the branch `base` run, but for those that take over half a minute. The report names each of these, and each changed file that no task is about: for them there is the complete run. When you name tasks yourself, it says which others the change is about.
- **Passed means passed.** What passed, what was not reached by a change and what is the same program as one that passed are counted apart. The exit code is 0 only when that makes up every task of the plan; a task without a result is a failure, and so is a step that finds no file.
- **Killed is not failed.** A task that the system ended, that passed its time or its memory, is tried once more with nothing of its run beside it and half the budget set aside, and is reported as killed when that happens again.

```
sh tools/check/install.sh LYCHEE HOME [LYCHEE_FOR_LINUX]     once for a machine
HOME/bin/check start                 every task; check start db 'interp:*' for some
HOME/bin/check start --touched       the tasks about the files that differ from the base branch
HOME/bin/check wait 17 --for 300     exit code: 0 passed, 1 not, 3 not over yet
HOME/bin/check quiet --for 10        no task starts for 10 minutes, after the running ones have ended: for measuring
HOME/bin/check start --fresh         takes nothing from earlier runs; --part 2/4 is the second of four parts
sh tools/check/run.sh CHECK ...      both, for a machine that does nothing else, such as one of a CI
```

## The project file

`check.json`, in the root of the repository. A step is a command, as a list of arguments, and `each` makes one task of it for every file of a pattern:

```json
{
 "name": "shop",
 "words": {"windows": {"python": "python"}, "linux": {"python": "python3"}},
 "build": {"reads": ["src", "build.lych"], "cmd": ["{python}", "build.lych"], "makes": ["out/shop"]},
 "steps": [
  {"name": "unit:{name}", "each": ["tests/*.py"], "cmd": ["{python}", "{file}"], "secs": 60, "must": ["0 failed"]}
 ]
}
```

| Field | Meaning |
|---|---|
| `words` | what `{word}` stands for in commands, per system. `{home}`, `{tree}` (the copy of the files), `{tmp}` (a directory for this task alone), `{file}` and `{name}` are always there |
| `build` | done once for each state of the files that it `reads`; what it `makes` is kept |
| `each`, `list`, `but` | files, or the lines that a command prints; one task for each, without those named in `but` |
| `named` | true for tasks that only run when somebody names them; the report says that they did not run |
| `when` | a command that fails where the machine lacks what the step needs; the report names such steps |
| `on`, `env` | systems; variables |
| `base` | in the project: the branch that changes start from |
| `touch` | files, written as in `reads`, that the task is about, for `--touched`. `src/main.c^` is a file with those it names itself, and their parts: with `db.c` also `db_*` |
| `always` | true for a task that runs whenever one of these files has changed, also when only others were named: for what is short and easily forgotten |
| `ram` | true for a task that waits for the disk again and again, when the disk is no part of the test: on Linux its `{tmp}` is in memory (`/dev/shm`), where that has room and lets programs run |
| `dir` | the directory to run in, from the root |
| `reads` | the files a task gets: `src/*` (a * also stands for slashes), `src/main.c+` with all that it leads to (`follow`), `-src/old/*` without these, `@name` a list in `sets`, `~out/shop` there but not counted, since what it is made of is in the list. Without `reads` a task gets all files and always runs |
| `follow` | how a file names others: `files`, `marks` (what stands before the name, at the start of a line; with * anywhere), `ends`, and `tries`, the paths to look for. A name that is not found makes the task depend on every file, unless `ignore` |
| `make`, `make_env`, `covers`, `unless` | commands that write what `cmd` runs to `{made}`; the files that these speak for, which are gone when `cmd` runs; texts in what they print, or after `file: ` in the file of the task, that say that the network, the clock or chance have a part in the result. When what is made is the same byte by byte, and none of `unless` is there, the result holds |
| `repeats` | for a step without `make`: its result is decided by the files alone. Such results count for 14 days, others for one |
| `versions`, `minds` | commands that print the versions of the programs used, and starts of names of variables: both are part of every sum |
| `slow` | seconds of the long tasks, for a machine that has not run them: what `--part` balances with |
| `needs` | memory in MB that a task needs, also when less was measured: a short peak is easily missed |
| `secs`, `mem`, `load` | time limit (900); memory to set aside while nothing is known (2500 MB; measure it, since a CI knows nothing and waits for that memory); percent of a processor to set aside at least |
| `vast` | true for a program that reserves far more addresses than it uses memory: it starts without a limit of the system, and only the look at what it uses, some times a second, stops it |
| `must`, `never` | texts that the output of a success has, and does not have |
| `signs`, `killed` | texts that mark the lines worth showing; texts that say that a program was killed and did not fail |
| `copies` | files whose content a step repeats, with their SHA-256: a run fails when one changes |

**A project file is a program.** It starts whatever it names, with your rights: read the one of a stranger's repository before you use it, as you would read its build script.

## What it does to the machine

It writes only in HOME and, in WSL, in `~/.lychee-check` and `/dev/shm/.lychee-check`. On a machine with more than four processors tasks get six of ten: people work there too. It ends only processes that it started and what those started; they end with the runner, however that ends ([std/proc](../../docs/modules/proc.md)). A task may not have more memory than twice what it needed before, or 4 GB: a job object holds all its processes to that on Windows, `RLIMIT_DATA` each of them on Linux, where the runner also watches their sum. On Linux it may not have more than 1000 processes either. The tool uses no network and no special rights.

## The files

`check.lych` has the commands, `runner` a run on one system, `task` one task, `side` what they share, `wsl` the Linux side of a run on Windows, `queue` the budget, `plan` the project file, `reach` selection, `report` what is printed, `files` paths and the lock, `sys` what is needed from the system, by std/proc; the two main files differ in how they ask how busy the processors are. `check_test.lych` has the tests.
