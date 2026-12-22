# std/proc

Programs that are started without waiting for them: how they are doing, what they use, and an end that reaches everything they started. `run` waits for a program and collects its output; it needs no import, and since it takes the same `RunOptions` it also has a directory, a file for the output and a limit of memory ([REFERENCE.md](../REFERENCE.md#other-programs)).

```
struct Proc { id int, born int, state []int }      JSON takes it
struct ProcUse { memory int, peak int, cpu_ms int }

proc_start(cmd []str, RunOptions{...}) !Proc       takes dir, env, output, memory, detached; no shell
proc_wait(p, ms int) ?int                          its exit code, none while it runs; 0 only asks, -1 waits without a limit
proc_use(p) ProcUse                                of it and all it started, in bytes and ms; also after its end
proc_stop(p, ms int)                               ends it and all it started; with ms it is asked first and has that long
proc_born(id int) int                              when the process with this id started, 0 for none
proc_id() int                                      the id of this program
memory_total() int   memory_free() int             bytes of the machine, or of the container
```

```
p := proc_start(["server", "--port", "8080"], RunOptions{dir: "/srv/shop", output: "log.txt", memory: 500 * 1048576})?
code := proc_wait(p, 60000)
if code == none {
	println("still running, ${proc_use(p).memory / 1048576} MB")
	proc_stop(p, 5000)
}
```

- **It ends with this program**, with all that it started, however this program ends: `exit`, an error, Ctrl+C, or killed from outside. So does what it left running when it ended by itself: `proc_wait` returns after that. `RunOptions{detached: true}` is for what has to stay: it survives this program and the terminal, and without `output` what it prints goes nowhere. One started by a program that is itself under `proc_start` still belongs to that one: whoever stops the outer program stops all.
- **Input and output.** Its input is empty. Without `output` it writes where this program writes. The file of `output` is made anew each time, and gets both outputs. `dir` is for the program: the paths of `output` and of the program itself are meant from the directory of this one. It gets the standard handles and no other, whatever this program has open.
- **The exit code** is a signed number of 32 bits, on Linux minus the signal when one ended it, and -9 on both systems after `proc_stop`.
- **Asked to end** means SIGTERM on Linux and Ctrl+Break on Windows, to the program and its group: `stopping()` sees both. On Windows only programs of one console can ask each other, so a detached one is ended at once there.
- **A `Proc` in JSON** can be read by another program, or after a restart: `proc_wait` says whether it still runs (its exit code is only told to the program that started it: others get -1), `proc_use` and `proc_stop` work. On Windows a detached program has to be running for that; what it left behind after its own end is not found any more.
- **Process ids are used again.** `proc_born(id) == born`, with a number noted before, says that it is still the same process. Compare the number, it is no date.
- **Memory.** On Windows `memory` limits the program and all it starts together, and what `proc_use` counts is memory that belongs to them alone. On Linux the limit is for each process (RLIMIT_DATA; a limit of the sum needs special rights), `memory` is the sum of what they have in RAM, shared pages counted for each, and `peak` is the largest sum that `proc_use` saw or the most that one process had, whichever is more: for a true peak ask now and then. Allocating past the limit fails, so most programs end with an error of their own. When a Linux machine runs out of memory, programs with a limit are ended before others.
- **Processor time** counts the program and all that ended or runs below it. On Linux it grows in steps of 10 ms while it runs.
- Use a `Proc` in one thread. The program does not end with the thread that started it. (One of `start` does on Linux.)

On Linux a small process stands between this program and each that it starts, named like this program in a list of processes. It is the parent of all that the program leaves behind, also of what starts a session of its own, which is how nothing is missed. It needs `/proc`. On Windows a job object does that.

WebAssembly and microcontrollers have none of this: a program that uses it does not compile for them (E051).

## Files

What such programs need besides, in `std/fs`:

```
file_size(path) !int                  bytes, without reading it
file_time(path) !int                  the last change, in milliseconds since 1970; also of a directory
replace_file(path, data) !            readers find the old contents or the new, never a part, also after a crash
lock_file(path, ms int) !int          for this program alone; waits for at most ms, then fails: "x is locked by another program"
unlock_file(lock)                     the end of the program does it too
```

- A lock holds between programs and between threads, for those that ask for it. Windows and WSL do not see each other's.
- `replace_file` writes a new file beside the old one and gives it its name, so it needs the right to make files there. The permissions stay on Linux; on Windows the file gets those of its directory. A link still points to the file, which has the new contents. On Windows it waits up to 2 seconds for programs that have the old one open without sharing it.
- `read_file` reads the files of `/proc`, which say that they are empty.
