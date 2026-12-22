# check

Runs the tests of a project in the background, on one machine that several people or agents use at once. Written in [Lychee](https://github.com/martindevbr/lychee); it needs `git` and `tar`, and for Linux tasks on Windows, WSL.

- **One queue for the machine.** Runs of all worktrees, on Windows and in WSL, share one budget of memory and processors. A task starts only when what it needed before fits; what is not known counts as large. There is no daemon: a run is a process that writes its own file in the queue, and the others notice when it is gone.
- **Runs do not wait for you.** `check start` returns at once with a number. `check wait 17` returns at the first new failure, with the lines that matter and the path of the log.
- **A run has its own copy of the files**, as they were at the start, so you can go on editing.
- **Killed is not failed.** A task that the system ended, that passed its time or its memory, is tried once more with nothing of its run beside it and half the budget set aside, and is reported as killed when that happens again.

```
sh tools/check/install.sh LYCHEE HOME [LYCHEE_FOR_LINUX]     once for a machine
HOME/bin/check start                 every task; check start db 'interp:*' for some
HOME/bin/check wait 17 --for 300     exit code: 0 passed, 1 not, 3 not over yet
```

## The project file

`check.json`, in the root of the repository. A step is a command, as a list of arguments, and `each` makes one task of it for every file of a pattern:

```json
{
 "name": "shop",
 "words": {"windows": {"python": "python"}, "linux": {"python": "python3"}},
 "build": {"reads": ["src", "build.py"], "cmd": ["{python}", "build.py"], "makes": ["out/shop"]},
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
| `on`, `env` | systems; variables |
| `copy` | a name: the tasks of this step run in a copy of the files of its own, since they write some that others would see |
| `secs`, `mem` | time limit (900); memory to set aside while nothing is known (2500 MB) |
| `must`, `never` | texts that the output of a success has, and does not have |
| `signs`, `killed` | texts that mark the lines worth showing; texts that say that a program was killed and did not fail |
| `copies` | files whose content a step repeats, with their SHA-256: a run fails when one changes |

**A project file is a program.** It starts whatever it names, with your rights: read the one of a stranger's repository before you use it, as you would read its build script.

## What it does to the machine

It writes only in HOME and, in WSL, in `~/.lychee-check`. It ends only processes that it started, known by their job (Windows) or by their session and a variable of their environment (Linux), with process ids checked against the time they started. A task may not have more memory than twice what it needed before, or 4 GB: a job object holds all its processes to that on Windows, `RLIMIT_DATA` each of them on Linux, where the runner also watches their sum. It uses no network and no special rights.

## The files

`check.lych` has the commands, `runner` a run, `queue` the budget, `plan` the project file, `report` what is printed, `files` paths and the lock, `sys` what is needed from the system and `sys_windows`, `sys_linux` that. `check_test.lych` has the tests.
