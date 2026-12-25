# 13. A failing run that can be repeated

**The problem:** a program that failed once is asked about by changing it and running it again: a `println` goes in, the program runs, the output is read, the next `println` goes in. Each round costs a turn of the agent, an edit and an output, and it only works while the failure comes back. With a request from outside, the clock, random numbers or threads in it, it often does not.

**The idea:** `lychee run --record FILE` writes down everything that comes from outside. `lychee replay FILE` runs the same program again with those answers and touches nothing outside. Questions go to the past run: the values of an expression each time a line ran, who changed a list last, the last lines before the error.

## What exists

| Tool | How it records | What it costs | What it needs |
|---|---|---|---|
| [rr](https://rr-project.org) | system calls and signals of a Linux process, one thread at a time | little for one thread, all cores but one for the others | Linux, counters of the processor, which most virtual machines do not give; gdb |
| [Time Travel Debugging](https://learn.microsoft.com/windows-hardware/drivers/debugger/time-travel-debugging-overview) (WinDbg) | instructions and what they read | Microsoft names a large overhead and [5 to 50 MB a second](https://learn.microsoft.com/en-us/archive/blogs/windbg/time-travel-debugging-ttd-file-size) | Windows, administrator |
| [Replay.io](https://docs.replay.io/basics/replay-mcp/overview) | the calls of a browser | a browser of its own, recordings on their servers | JavaScript; answers agents over MCP |
| [Undo](https://docs.undo.io/UndoAIWithYourAgent.html) | as rr, without the counters | commercial | Linux, C, C++, Go, Java; answers agents over MCP |

So neither recording nor answering an agent is new. What is different here: the library is one layer of system calls that we own, threads share nothing, and the compiler has an interpreter for whole programs. So the recording is a few hundred lines of Lychee inside the program, it holds only answers, and a recording made on a Linux server is repeated on Windows. A question is an expression of Lychee that the compiler checks and puts into the past run, so there is no debugger to speak to.

## The smallest version

1. The compiler turns every system call into a call of `std/os_linux_record.lych`, which makes it and writes down the answer. A program built without `--record` is the same file as before.
2. Threads take turns while recording: one has the turn and gives it up at calls that can wait. The order of the turns is in the recording.
3. The interpreter runs the program again and takes every answer, and the order of the threads, from the file. The bytes that the program wrote are in the recording as a checksum, so a repetition that leaves its path says so.

## What decides

| Number | Aim | Given up at |
|---|---|---|
| programs of `tests/` and `examples/` whose repetition is the same, byte for byte | all but named exceptions | below 90% |
| slowdown while recording, a program that computes / a web server | 1.05 / 1.5 | 2 / 5 |
| size | what the program read, plus 10 bytes per call | 3 times that |
| tokens to find a planted bug, against `println` and running again | half | above 80% |

## What came out

Measured on a Ryzen 5 5600GT with 6 cores, in WSL 2, with other work on the machine.

**The same, byte for byte** (standard output, standard error and exit code of `--record` against `replay`):

| Programs | The same | The others |
|---|---|---|
| suites of `tests/`, which use files, time, random numbers, threads, other programs, sockets, TLS and databases | 110 of 112 | two print from another program that writes to the same output, which is not recorded |
| `examples/`, nine of them servers that got 180 requests each and then a stop signal | 16 of 19 | three were ended by the signal itself: the output is the same, the exit code cannot be |
| a server of a JSON API under 80,000 requests, 1 and 8 connections | all | |

Seven things had to go for that, found by programs that left their recording: addresses as a source of random numbers; the vector code for floats, whose sums end in another digit; the limit of addresses, by which the heap chose its blocks; stacks of 8 MB for hundreds of threads in the memory of the interpreter; the cipher of a TLS server, chosen by what the processor can; its session tickets, which had an address in them; and the trace of a caught error, which went on to `main` in the interpreter. The two of TLS showed 11,000 events after the start.

**Slowdown** (median of nine, or two runs for the server):

| Program | not recorded | recorded | |
|---|---|---|---|
| computes: a sieve, a map, a sort | 0.62 s | 0.65 s | 1.05 |
| writes and reads 100,000 small files | 1.98 s | 2.11 s | 1.07 |
| server, 1 connection | 3,300 to 3,700 requests a second | 3,300 to 3,500 | about 1 |
| server, 8 connections, 6 cores | 19,000 to 51,000 | 4,800 to 13,600 | **3 to 6** |
| the same server held on one core | 7,900 to 20,000 | 4,800 to 13,600 | 1.3 to 1.8 |

The aim for a server under load was missed: threads take turns, as with rr, so a server with work for six cores has one. A first version that gave up the turn at every call that might wait reached 5,000 to 7,000; one that keeps it when the call has something to do already reached twice that.

**Size:** the middle suite of `tests/` has 12 KB. A request of the server takes 140 bytes, a small file written and read again 300 bytes, which is about 40 bytes for a call and more than the 10 that were the aim: the structs of the system are written as they are. Programs that read much have large files: a test of std/db that reads its file again and again made 264 MB.

**The repetition** runs in the interpreter: 7.6 s for the program that computes in 0.6 s, 132 s for the 80,000 requests. Suites of ciphers take minutes; the longest, the TLS server, 15.

**Tokens** (o200k_base; five planted bugs; what an agent writes and reads after the first failure: commands, edits, output). For `println` the first guess of the place is right each time and the edit is taken back with one `git checkout`, which is the best case for it:

| Bug | replay | println | |
|---|---|---|---|
| division by zero, the cause in another function | 143 | 164 | 87% |
| a call changes the list of its argument | 185 | 234 | 79% |
| a cache keeps a key whose value is gone | 318 | 579 | 55% |
| a sum that depends on the order of threads, wrong now and then | 272 | 245 | 111% |
| one request of a server answers 500 | 258 | 500 | 52% |
| together | 1,176 | 1,722 | **68%** |

The aim of half was missed. The first version of `--why` printed the source of each line and took 112%, more than `println`; what an agent has read already was the waste. We wrote the bugs and chose the questions, so this says what the answers cost, not what an agent would do. What the table does not count is in favour of the recording: a wrong first guess costs `println` another edit and run, and a question only its answer.

**What it costs those who do not use it:** nothing in their programs (82 programs for both systems are the same files as before), and 128 KB (2.2%) in the compiler.

## What is missing

- **Recording on Windows.** Programs for Windows call DLLs, so each function would need a list of what it writes to memory, and the interpreter a Windows layer. Until then a program is recorded in WSL.
- **Threads on several cores.** Threads of Lychee share only what the library has in raw memory, so it could be enough to order those places. That would take out the 3 to 6 of the server.
- **Starting in the middle.** Each question runs the program from the start, twice.
- **Machine code for the repetition** of long runs.
- Packages are not in the recording, and other programs that a program started are not recorded.
