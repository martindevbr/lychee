# std/log

Log lines with a level and fields, and counters and times for Prometheus. One event is one line on standard error:

```
import "std/log"

log_info("order paid", {"order": "${id}", "user": u.name})
log_error("mail failed", e)

2026-12-22T17:43:56.120Z INFO  order paid order=12 user=ann
2026-12-22T17:43:57.004Z ERROR mail failed detail="connection refused"
```

```
log_debug(msg str, fields)          fields are a map or a struct, whose fields become those of
log_info(msg str, fields)           the line; a text, such as the message of an error, becomes
log_warn(msg str, fields)           the field `detail`; "" is no field
log_error(msg str, fields)
log_setup(level str, json bool) !   for the whole program: "debug", "info", "warn", "error" or
                                    "off", and JSON or text. Without it: "info", text
log_on(level str) bool              whether lines of a level are written
log_id(id str) str                  the request that this thread works for
log_count(name str, labels, n int)      adds to a counter
log_time(name str, labels, start int)   notes the time since `start`, a value of time_ms()
log_metrics() str                       all counters and times
```

The values of a map have one type, so mixed ones go in as text, `{"order": "${id}", "user": u}`, or as a struct. With JSON the line is an object with `time`, `level`, `msg`, `request` and then the fields, numbers, lists and structs as such:

```
{"time":"2026-12-22T17:43:56.120Z","level":"info","msg":"order paid","request":"k3Jd9xQ2mPwa","order":"12","user":"ann"}
```

The time is UTC. What the program printed before comes out first. Lines of several threads never mix, whatever their length; text that the program writes with `eprintln` can.

**The request.** `id := log_id(req.headers["x-request-id"] or "")` at the start of a handler puts `request=ID` on every line of this thread until the next call. An id from outside is taken when it has 1 to 64 letters, digits, `-`, `_` or `.`; otherwise a new one is made. It belongs to the thread: pass it along in a message and call `log_id` there, as [examples/reports.lych](../../examples/reports.lych) does. The jobs of [std/jobs](jobs.md) have `job-ID`.

**Text from outside.** A message or value with a line break, a quote or a control character is written in quotes with escapes, and so is a message with a `=`, so nobody can add a line or a field. Orders for terminals, characters that turn the direction of writing and those that cannot be seen are escaped, and bytes that are not UTF-8 become U+FFFD: a JSON line is always valid. A field named `time`, `level`, `msg` or `request` is written as `field_time` and so on. `tests/tools/log_check.py` reads 40,000 lines of hostile text back with Python.

**Secrets.** The value of a field is written as `[hidden]` when its name contains `passw`, `pwd`, `passphrase`, `token`, `secret`, `authorization`, `cookie`, `credential`, `apikey` or `privatekey`, in any case, with or without `_`, `-`, `.` and spaces, at any depth of a struct, list or map. That also hides a harmless `tokens: 120`: give it another name. Only names count: a password inside a message, an address or the text of an error is written as it is.

**What a line costs.** A line whose level is off costs 5 to 8 ns, but its fields are made before the call: a map of two costs 400 to 500 ns, a struct 20 to 35. In a loop that counts, ask first: `if log_on("debug") { ... }`, 11 to 18 ns. A line that is written takes 5 to 9 microseconds, as measured on a busy PC.

## Counters and times

```
log_count("orders", {"pay": "card"}, 1)
t := time_ms()
...
log_time("report", "", t)
```

Serve `log_metrics()` at `/metrics` with the type `text/plain; version=0.0.4`, where only the machine that collects it gets it:

```
# TYPE orders_total counter
orders_total{pay="card"} 12
# TYPE report_seconds histogram
report_seconds_bucket{le="0.005"} 0
...
report_seconds_sum 3.21
report_seconds_count 4
```

Names get `_total` or `_seconds` at the end when they lack it, and characters that Prometheus does not take become `_`. The limits of the buckets are 5, 10, 25, 50, 100, 250 and 500 ms, 1, 2.5, 5 and 10 s. Labels are a map or a struct, `""` for none; the same labels in another order are the same series.

When the program has a server of `http_serve` or `web_serve`, these come with the others. The workers count objects from the first call of `log_metrics` on, and a program that never calls it carries nothing of this:

| | |
|---|---|
| `http_connections`, `http_threads` | open connections, and the threads that serve them |
| `http_objects` | the values that live in these threads, to some 60 for each |
| `http_left_objects_total{path="/orders/*"}` | how many values more there were after the requests for a path than before |
| `process_resident_memory_bytes` | the memory of the program (Linux) |

A handler that keeps nothing never shows under `http_left_objects_total`. A path that grows there with every request keeps something: a list or map in the state that only grows. In a program whose values can refer to each other in cycles, a path that leaves such cycles behind shows too, although they are freed later: then `http_objects` does not go on growing. A cache shows too, but stops growing. A part of a path that has a digit or more than 32 characters counts as `*`; the first 63 paths have a line each, and all others are `other`.

Threads share nothing, but these numbers are in shared memory, and every thread adds to them with one atomic instruction: nothing is collected from the threads and nothing is lost when one ends. Adding costs 100 ns without labels, up to 250 ns when four threads add to the same one, and 700 to 1000 ns with two labels. A program has at most 10,000 series, because labels with text from visitors could fill the memory: further ones are not kept, and `log_refused_total` counts how often that happened. The numbers start at zero with the program, which Prometheus expects.

## Where it works

Windows, Linux and WebAssembly, where each thread has settings and numbers of its own. A chip has no clock, so a program for one that logs does not compile: use `println` there.
