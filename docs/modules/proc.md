# std/proc

Programs that are started without waiting for them: how they are doing, what they use, and an end that reaches everything they started. `run` waits for a program and collects its output; it needs no import, and since it takes the same `RunOptions` it also has a directory, a file for the output and a limit of memory ([REFERENCE.md](../REFERENCE.md#other-programs)).

```
proc_open(cmd []str, RunOptions{...}) !ProcOpen    with its input and outputs as channels: see below
pty_open(cmd []str, cols int, rows int, RunOptions{...}) !ProcOpen    the same in a terminal of its own
pty_size(p Proc, cols int, rows int) !             another size for that terminal
struct Proc { id int, born int, state []int }      JSON takes it
struct ProcUse { memory int, peak int, cpu_ms int }

proc_run(cmd []str, RunOptions{...}) !int          in the place of this one, its exit code; takes dir, env, without: see below
proc_start(cmd []str, RunOptions{...}) !Proc       takes dir, env, without, output, memory, joined, leaves, detached; no shell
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

- **It ends with this program**, with all that it started, however this program ends: `exit`, an error, Ctrl+C, or killed from outside. So does what it left running when it ended by itself: `proc_wait` returns after that. `RunOptions{detached: true}` is for what has to stay: it survives this program and the terminal, and without `output` what it prints goes nowhere. `RunOptions{leaves: true}` is in between, for a build that starts a server for the next build: the program ends with this one, and so does what it left running, but not earlier; `proc_stop` after its end still ends that. One started by a program that is itself under `proc_start` still belongs to that one: whoever stops the outer program stops all.
- **`proc_run` stands in for this program**, as `lychee run` does for the program that it has compiled: it has the terminal, the input and the outputs of this one, and the two end together. On Linux and macOS SIGTERM, SIGINT and SIGHUP go on to it, and its end is waited for, when the main thread calls `proc_run`, for one program at a time; in other threads it only runs and gives the exit code (minus the signal when one ended it), and such a signal ends all. Ctrl+C is not passed on, since the terminal sends it to both; when this program is killed, the system ends it too, on Windows and Linux, but not on macOS. What it started with `detached` stays, and on Linux and Windows so does what it started with `run`.
- **Input and output.** Its input is empty. Without `output` it writes where this program writes. The file of `output` is made anew each time, and gets both outputs. `dir` is for the program: the paths of `output` and of the program itself are meant from the directory of this one. It gets the standard handles and no other, whatever this program has open.
- **The exit code** is a signed number of 32 bits, on Linux minus the signal when one ended it, and -9 on both systems after `proc_stop`.
- **Asked to end** means SIGTERM on Linux and Ctrl+Break on Windows, to the program and its group: `stopping()` sees both. On Windows only programs of one console can ask each other, so a detached one is ended at once there.
- **A `Proc` in JSON** can be read by another program, or after a restart: `proc_wait` says whether it still runs (its exit code is only told to the program that started it: others get -1), `proc_use` and `proc_stop` work. On Windows a detached program has to be running for that; what it left behind after its own end is not found any more.
- **Process ids are used again.** `proc_born(id) == born`, with a number noted before, says that it is still the same process. Compare the number, it is no date.
- **Memory.** On Windows `memory` limits the program and all it starts together, and what `proc_use` counts is memory that belongs to them alone. On Linux the limit is for each process (RLIMIT_DATA; a limit of the sum needs special rights), `memory` is the sum of what they have in RAM, shared pages counted for each, and `peak` is the largest sum that `proc_use` saw or the most that one process had, whichever is more: for a true peak ask now and then. Allocating past the limit fails, so most programs end with an error of their own. When a Linux machine runs out of memory, programs with a limit are ended before others.
- **Processor time** counts the program and all that ended or runs below it. On Linux it grows in steps of 10 ms while it runs.
- **Threads.** Each thread may wait for a program, ask about it and stop it, with a copy of the `Proc` of its own (`spawn` and channels make one): all are told the same exit code, also when another thread stopped it. After the end of 1,000 more programs a copy that has not asked before gets -1. The program does not end with the thread that started it. (One of `start` does on Linux.)

On Linux a small process stands between this program and each that it starts, named like this program in a list of processes. It is the parent of all that the program leaves behind, also of what starts a session of its own, which is how nothing is missed. It needs `/proc`. On Windows a job object does that.

WebAssembly and microcontrollers have none of this: a program that uses it does not compile for them (E051).

## Talking to a program that runs

```
struct ProcOpen { proc Proc  input chan str  out chan str  err chan str }

c := proc_open(["python", "-i", "-q"], RunOptions{lines: true, joined: true})?
send(c.input, "print(6 * 7)\n")
println(recv(c.out, 5000)?)            // 42, as soon as it is there
close(c.input)                         // the end of its input
for s in c.out { println(s) }          // until the program has ended
code := proc_wait(c.proc, -1)
```

`select(c.out, other, ms)` waits for a program and anything else at once. Of the options it takes `dir`, `env`, `without`, `memory`, `leaves` and these two:

- `lines: true` gives a line per message, without its line break. A line above 1 MB comes in parts.
- `joined: true` sends its errors to `c.out` too, in the order in which it writes them; `c.err` then gives nothing. `run` and `proc_start` take `joined` as well.

Without `lines` a message is what the program has written so far, up to 64 KB. It never ends inside a UTF-8 letter, so each can be shown or sent on; bytes that are no UTF-8 come as they are.

- **Nothing waits for ever.** `send` never waits, whether the program reads or not, and writing everything before reading anything is fine. What was sent to a program that has ended is dropped. When 256 pieces (16,384 lines) of output wait to be received, the program has to wait, as with any pipe; not while `proc_wait` waits for its end, which then takes everything in. The errors may wait in any number: receive them, or join them, when a program writes many.
- **The channels close with the program.** What it has left running ends then too, and does not hold them open; with `leaves` it goes on, and they close once nothing has come for 0.3 seconds after the end. What keeps writing keeps `c.out` open, so `for s in c.out` ends only after `proc_stop`; what writes after they have closed gets SIGPIPE on Linux, which ends most programs: send the output of a server to a file. A program that itself runs on does so too when nobody has the channels any more: its input ends, its output is dropped.
- **Threads.** The channels may go to other threads: one reads, another writes, a third waits for the end or stops the program.
- **Windows.** No console window opens in a program without a console. The arguments for `.cmd` and `.bat` files are written so that `cmd.exe` changes nothing in them.
- Everything in the first list above holds here too: the program ends with this one, however that ends.

Three or four threads of the library carry the data for each program.

## Programs in a terminal

A shell, an editor, whatever asks for a password or draws on the screen wants a terminal. `pty_open` gives it one, as the window of a terminal does:

```
c := pty_open(["cmd"], 120, 30, RunOptions{dir: home})?      // or ["bash", "-l"]
send(c.input, "dir\r")                 // keys: "\r" is Enter, "\x03" Ctrl+C, "\x1b[A" the arrow up
for s in c.out { show(s) }             // what the screen gets: text with escape sequences
pty_size(c.proc, 100, 40)?             // the window has another size
close(c.input)                         // closes the window: the program is told, and ends as a rule
```

- `c.out` has the sequences of xterm, in pieces of whole letters; a program for a page gives them to xterm.js. `c.err` gives nothing, since a screen has one output. It takes `dir`, `env`, `without`, `memory` and `detached`; on Linux `TERM` is `xterm-256color` unless `env` says otherwise.
- `proc_wait`, `proc_use` and `proc_stop` work as above; asked to end means here that its window closes. `pty_size` does nothing once the program has ended.
- **What stays when it closes.** Nothing, as with every program of `proc_open`. With `detached: true` the programs stay that are no longer in the terminal: on Windows those with a window and those with a console of their own (`start notepad`), on Linux those that ignore SIGHUP or have a session of their own (`nohup`, `setsid`). The program itself and what still uses the terminal are told that it closes, and end as a rule. Without `detached` what still runs 6 seconds later is ended. `proc_stop` ends all of them in both cases, unless the time given to it was enough for the program to end by itself.
- On Windows the system draws the screen anew from what the program does, so the output is not letter by letter what it wrote. That needs Windows 10 of October 2018 or later.

## Files

What such programs need besides, in `std/fs`:

```
file_size(path) !int                  bytes, without reading it
file_time(path) !int                  the last change, in milliseconds since 1970; also of a directory
replace_file(path, data) !            readers find the old contents or the new, never a part, also after a crash or a power cut
create_file(path, data) !bool         makes it once, for this user alone: false when something is there; of several at once one gets true
lock_file(path, ms int) !int          for this program alone; waits for at most ms, then fails: "x is locked by another program"
unlock_file(lock)                     the end of the program does it too
```

- A lock holds between programs and between threads, for those that ask for it. Windows and WSL do not see each other's.
- `replace_file` writes a new file beside the old one and gives it its name, so it needs the right to make files there. The new file gets the permissions of the old one with its access list, on Linux its owner and group as far as this user may give them (a group that it cannot keep may do no more than everybody), on Windows its attributes and the time it was made; when that would let more people read it, the call fails and the old file stays. A link still points to the file, which has the new contents; on Linux one whose file is missing gets it. Pipes, devices and directories are refused. Who has the old file open goes on reading the old contents. On Windows that works only for programs that opened it so that it may be deleted, as `read_file` does, and on NTFS: for others it waits up to 2 seconds, then fails. A file that this user may not delete is refused. What only the old file had besides is not carried over: compression, encryption (EFS), further streams, attributes set by programs (xattr), setuid, and its other names (hard links), which keep the old contents. A program that is killed while it saves may leave its new file, `name.1234-0.new`.
- `create_file` writes a new file beside, `.new-...`, and gives it the name only when nobody has it. The file is its user's alone on Linux; on Windows it has the permissions of its directory. When the program is killed on the way, the new file may stay, with all the data in it: the next `create_file` that makes this file removes it, and it reads the directory for that. In WebAssembly the look and the move are two steps, so two programs at once are not kept apart.
- `read_file` reads the files of `/proc`, which say that they are empty.
