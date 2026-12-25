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
