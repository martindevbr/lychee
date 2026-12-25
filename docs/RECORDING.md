# Runs that can be repeated

A program that failed once does not always fail again: a request, the clock, a random number or the order of threads was part of it. `--record` writes all that comes from outside into a file while the program runs, and `lychee replay` runs it again from that file, exactly, as often as wanted. Nothing outside is touched then: no file is written, no connection opened, no program started. [The research page](research/13-replay.md) has the measurements and what other tools do.

```
lychee run --record bug.rec main.lych a b     as run, and writes bug.rec
lychee test --record bug.rec --only cart shop_test.lych
lychee build --record main.lych -o main       this program records when LYCHEE_RECORD names a file

lychee replay bug.rec                         the same output, error and exit code
lychee replay bug.rec --why                   the error: the calls that led there, with the variables on those lines
lychee replay bug.rec --at 40 x len(xs)       both values each time before line 40 ran, the last 10
lychee replay bug.rec --changes 40 xs         which lines changed what line 40 calls xs, in any function
lychee replay bug.rec --lines --last 20       the last 20 lines that ran
lychee replay bug.rec --edited                the files as they are now, with what came from outside then
```

`--at` and `--changes` take `FILE:LINE` for another file than the main one. An expression is any expression of Lychee that the line could have; it is checked like one, and a runtime error in it is its value. When the line itself makes the variable, the value is that after the line; on the line of a loop it is that of each round. `--last N` gives more or fewer lines.

`--edited` shows whether a fix works on the run that failed. It goes on as long as the program asks the outside for the same things in the same order, and says where it does not. A call with another file name or other bytes gets the answer of then, and the line is named: `main.lych:5: open is given "b.txt" and was given "a.txt", whose answer it got`.

## Secrets

**A recording holds what the program read**: files, requests, answers of servers, keys that stood in them, its arguments, and its own source. Treat it like that data, and do not put it into a repository or a report of a bug without a look.

- Of the environment only the variables that the program asked for are there. The value is there for names that hold no secrets, such as PATH, HOME, LANG, TZ, TEMP, PORT and HOST, unless it holds an address (`://`), which may carry a password or a key; for every other name `*` of the same length stand in its place. The list is `__rec_plain` in [std/os_linux_record_calls](../std/os_linux_record_calls.lych).
- `lychee run --record bug.rec --keep DEBUG_LEVEL,DB_PATH main.lych` writes these values too, `--keep "*"` all of them. For a program made by `lychee build --record` they stand in LYCHEE_RECORD_KEEP. A repetition without a value that the program read says so under each answer, with the name: what was computed from it is wrong there, and the program may go another way.
- What the program sends or writes is there as a checksum only.
- What a child process prints straight to the terminal is not there, and the replay does not show it. What the program itself reads from the child is.
- The file has no checksum of its own: a damaged recording is mostly refused, but it may also replay with other values.
- On Linux the file is made for its user alone (mode 600). On Windows it has the rights of its directory.

## What it takes

Programs for Linux on x86-64 record; on Windows, `lychee run --target linux --record` does it in WSL. `lychee replay` runs on every system, so a recording of a Linux server is repeated on Windows. Programs for Windows cannot record: they call DLLs, which the interpreter does not have.

- **What a program writes must not depend on addresses** or on what the processor can. The library takes care of that; where it does not, the repetition says at which line it left the recording.
- **Threads take turns** while a program records, so one that computes on several processors takes as long as on one. There can be 65,536 threads at the same time, and any number one after the other.
- **A loop that only looks**, with `recv(c, 0)`, `select(c, 0)` or the clock, gives the turn away every 0.2 ms when others want it. Its clock goes in steps that grow to a millisecond, so that it writes a few KB a second. The interpreter repeats every look, which takes much longer than it took then: `recv(c, 100)` is better for both.
- Vector instructions for floats are not used, so that the interpreter gets the same digits. The last digit of a sum in std/linalg, std/stats or std/fourier can differ from that of the same program without `--record`.
- The interpreter is 10 to 100 times slower than machine code when a program computes, and more in the ciphers of std/crypto. Waiting takes no time.
- A recording ends at 1 GB or when its disk is full. The program says so in one line and goes on; the recording is good up to there.
- A program that is killed leaves a recording up to there. One that ran out of memory in the interpreter, which has 1 GB, or that ended because its stack was full, may end elsewhere.
- Other programs that it started are not recorded, only what they gave back.
- The recording has the source of the program, but not that of packages: `lychee get` them first. It is repeated by the version of lychee that made it.

## How it works

With `--record` the compiler makes a call of [std/os_linux_record](../std/os_linux_record.lych) out of every system call (`rc_calls` in [commands/record](../compiler/commands/record.lych)). That makes the call and writes down its answer. A program built without it is the same file as before.

One thread has the turn. It gives it up at a call that would wait, when it waits for another thread, and when it ends; each time a thread gets the turn is an event, so the events in the file are in the order in which things happened. Memory that threads share is thus only touched by the one whose event it is.

[interp/repeat](../compiler/interp/repeat.lych) runs the program in the interpreter. A thread that makes a system call waits until the next event answers it. When the program asks for something else than the event has, or writes other bytes, the repetition stops with a message: whatever came after would be made up.

A question is code: `--at` puts a call with the expression before the statement, in the tree of the program ([commands/replay_spots](../compiler/commands/replay_spots.lych)), and the interpreter takes the answer. The first repetition counts how often the line ran, the second one asks at the last times.

## The file

Numbers are of variable length, seven bits in a byte and the lowest first; one with a sign is doubled, and its bits turned when it is negative.

| Part | Contents |
|---|---|
| 64 bytes | `LYCHREC1`; the bytes of the file that count, 8 bytes; 1 when the program ended by itself, 8 bytes |
| the program | length and text: the version of lychee, the mode, then name, length and text of each file |
| arguments | their number, then length and text of each |
| events | until the end |

An event starts with its kind times two, plus one when it is about another thread than the one before; then that thread's number follows.

| Kind | Meaning | What follows |
|---|---|---|
| 0 | the thread goes on | the answer of its wait |
| 1 | the clock | which one, and the nanoseconds since it was last asked |
| 2 | the thread let others go first in a loop | how many times it was asked since the last event |
| 3, 4 | asked to stop; the program saw it in a loop | for 4 as for 2 |
| 5 | a variable of the environment | 1 when its value is left out; length and text |
| 6 | the end | the exit code |
| 7 | the clock told the last time again | how many times |
| 8 + n | Linux system call n | its answer; then for each argument that is an address its number plus 1, the size and the bytes without the zeros at the end (what the system wrote), or its number plus 9, the size and a checksum (what the program gave); then 0 |
