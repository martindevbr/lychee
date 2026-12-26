# std/wire

Functions of another program, called like one's own: on another computer, in a browser, on a microcontroller. The compiler checks the types on both sides; there are no routes, no JSON and no generated files.

```
// files.lych, imported by both programs
struct Opened { text str  size int }

struct Files {
	open fn(str) !Opened
	tail fn(str, fn(str) !) !                // a stream to the caller
	shell fn(chan str, fn(str) !) !int       // and one from the caller
}
```

```
import "std/wire"
import "files.lych"

fn main() ! {                                 // the program that offers
	wire_serve(8080, Files{open: open, tail: tail, shell: shell})?
}
```

```
import "std/wire"
import "files.lych"

fn main() ! {                                 // the program that calls
	api := wire_use[Files](wire_connect("ws://127.0.0.1:8080/")?)?
	println(api.open("main.lych")?.text)
	api.tail("app.log", line => println(line))?
}
```

```
wire_serve(port, api) !              offers the functions of api until the program is asked to stop
wire_accept(req, api) Response       the same on one path of a server that has others
wire_answer(api) !                   the same over standard input and output, and the serial port of a chip
wire_connect(url) !Wire              ws:// or wss://; in a page also a path, "/api"
wire_line(lines, out, shown) Wire    over two channels of lines, such as those of proc_open; other lines go to shown
wire_use[T](w) !T                    the functions of the other side; fails when its version does not fit
wire_cancel(w)                       stops the calls under way, from inside a function given to one
wire_close(w)
wire_encode(v) str                   a value as bytes, and back
wire_decode[T](data) !T

w.limit = 5000                       ms for each call without streams; 30000 at first, 0 for ever
w.silence = 60000                    ms that may pass in a call with streams with nothing coming; 30000 over lines, else 0
w.cancel = make(chan int)            a number sent to it by another thread stops the calls under way
```

## The interface

A struct whose fields are functions that can fail. Parameters and results are any types that `json_encode` takes: numbers, texts, lists, maps, optionals, structs, enums. A field `more ?fn() !` is a function that a side may leave out: `if f := api.more { f()? }`.

**A stream to the caller** is a parameter that is a function: `out(x)?` in the function calls the one that the caller gave. It waits while the caller is behind, and fails once he has gone. The caller ends the stream by failing: the call then fails with that error. **A stream from the caller** is a channel, which he closes at the end. Either has room for 64 KB on the way, and a value larger than that goes alone. No value is lost silently: over a serial line, where one can be, the call fails with `wire: a value of a stream was lost on the way`.

**Silence.** A call without streams has `w.limit`. One with streams may take as long as it likes, but over lines it fails when nothing came for 30 seconds, since the message that would have ended it may have been lost; set `w.silence` higher, or to 0, for a device that is slower than that. It does not count while a call is still sending: there a connection on which no byte goes for 30 seconds ends. The time that your own functions take, and that a channel of yours is empty, does not count. Over a WebSocket a program that has gone is noticed within about 90 seconds without it.

A call fails with the error of the function, or with one that begins with `wire: `: no answer in time, the connection is over, a runtime error over there (its text and place go to the error output of that program only).

## Where a function runs

A function that captures values runs in the thread that called `wire_serve`, one at a time, so state in memory needs no lock. Named functions, and literals that capture nothing, run on up to 32 threads at the same time, and those with streams on one of their own. With `wire_accept` functions must not capture; with `wire_answer` there is one thread, and no channels as parameters.

A `Wire` belongs to the thread that made it. Another thread opens its own connection. A call may be made inside of a function given to another call.

## New versions

```
$ lychee wire release files.lych 1.0
files.wire: release 1.0
```

keeps the types of this version in `files.wire`, a text file that belongs beside the source. From then on each `build`, `run` and `check` compares, and says which programs out there would stop working and what to write instead:

```
files.lych:2:1 E054 programs of release 1.0 that call Files do not fit any more: Opened.size: it was `int` and is `str` | fix: keep `int`, and give the new values in a field of another name
```

Fields and functions are matched by name, so their order is free. New functions, new fields in what old programs only receive, and new parameters and fields that are `?T` fit. A variant `Unknown` in an enum from its first release takes variants that come later. Take a release out of the file when none of its programs is in use. `lychee wire release files.lych 1.0 servers` is for programs that offer and stay behind, such as devices; `both` for both.

Programs that differ compare once, when they connect: they convert, or `wire_use` fails with each place that does not fit. Only the caller does that work.

`lychee wire files.lych` shows the interfaces and how each release fits, in both directions.

## Looking at it

```
$ LYCHEE_WIRE=calls.txt ./client
$ lychee wire read calls.txt
 1556511 > call 1 open("main.lych") within 30000 ms  (16 bytes)
 1556512 < done 1 open: Opened{text: "fn main() { }", size: 13}  (17 bytes)
```

The recording has everything that crossed, passwords too.

## Safety

Nothing here encrypts. Over a network call `http_tls` before `wire_serve`, or before the server that calls `wire_accept`; callers then use `wss://`, and `net_trust` for a certificate of your own ([tests/wire_tls.lych](../../tests/wire_tls.lych)). `wire_serve` lets in everybody who reaches the port, but no page of another site; to ask who it is, use `http_serve` and call `wire_accept` when the key or the cookie is right.

Messages have at most 16 MB (`WIRE_MAX`), values are at most 64 deep, a connection has at most 256 streams at once, and whoever sends more than there is room for is cut off. The bytes are in [WIRE.md](../WIRE.md).

What strangers can make a server hold is limited, for each connection and for all together:

```
wire_max_conn(64 * 1048576)       // 128 MB without it
wire_max_all(1024 * 1048576)      // 256 MB without it; both before the server starts
```

- **What counts:** messages, also those that are still coming in, the values in them, what waits in streams, the threads of streams, and answers that the caller has not taken. A message counts four times until it is read, because it is copied on its way to another thread, so one connection has room for one call of 16 MB at a time, or for many small ones. A call that has ended counts no more, but for 1 KB of one with streams, until the next message of its connection.
- **Beyond it** the call fails, for the caller too, with `wire: the calls under way of this connection need more than ... bytes (wire_max_conn)` or `wire: the server has too many calls under way; try again later (wire_max_all)`. Its connection and all others go on, and calls that hold less than 16 KB are answered in any case.
- **What does not count:** what your functions make themselves. A function that gives 16 MB for a small question can run 32 times at once (8 for each connection with `wire_accept`). Nor does the value that a function with streams is giving while it waits for a caller who does not read, with its message: 348 such streams with values of 3 MB took 3.2 GB at a limit of 256 MB.

Measured from outside with the defaults ([tests/wire_held.lych](../../tests/wire_held.lych)), the most that the server used on Windows, and on Linux after it:

| A stranger who keeps to nothing | without the limits | with them |
|---|---|---|
| 250 streams of 1 MB over one connection | 2368 MB | 290, 226 MB |
| 1000 streams of 1 MB over 40 connections | 9664 MB | 594, 484 MB |
| 40 calls with 2,000,000 empty texts each | 5766 MB | 535, 492 MB |
| 60 messages of 16 MB that never end | 1278 MB | 292, 243 MB |
| 800 answers of 8 MB that nobody reads | 482 MB | 580, 743 MB |

The last row is no better: there the memory is that of the functions. But a caller who does not read no longer keeps the threads of the others waiting.

## In a page, on a chip

In a program for WebAssembly `wire_connect("/api")` uses the WebSocket of the browser. A call waits while the page goes on. Only one thing can wait at a time, so functions given to `js_on` should send to a channel that `main` reads.

A chip offers with `wire_answer`; [examples/chip/wire.lych](../../examples/chip/wire.lych) is one and [examples/wire](../../examples/wire) has the program that calls it, with the simulator in the place of the board. It may still print lines for people. A computer has no function to open a serial port yet: `wire_line` takes the lines from whatever program does.

## What it costs

The same three routes and a terminal, both sides, without the types and the work itself ([docs/bench/wire](../bench/wire)): 289 tokens, against 959 with JSON, HTTP and a WebSocket.

| On one computer, busy with other work, 25 December 2026, three rounds | std/wire | JSON over a kept HTTP connection |
|---|---|---|
| a text of 100 bytes | 31 to 33 µs, 121 bytes | 34 to 37 µs, 207 bytes |
| a text of 20 KB | 60 to 69 µs | 332 to 346 µs |
| a text of 1 MB | 1.3 to 1.4 ms | 12.4 to 13.5 ms |
| 40 names there, 32 pairs of numbers back | 55 to 56 µs, 1458 bytes back | 118 to 121 µs, 2367 bytes back |
| 200,000 texts of 200 bytes as a stream | 2.7 to 3.6 s | 3.0 to 3.3 s, in a WebSocket |
| four callers at once, calls per second | 37,000 to 103,000 | 74,000 to 97,000 |

So small calls and streams are no faster than before; large ones are, mostly because a text is copied and not read letter by letter. The bytes on the way are without the headers of HTTP, 185 more for a small call there.

On the ESP32-C3 the example takes 39,504 bytes of flash, 3,300 more than the same device with commands as words that it takes apart itself and 15,700 fewer than with lines of JSON, and in the simulator 1,608 bytes for globals and heap and 544 of stack.
