# 13. Functions between programs

**The problem in one sentence.** Two programs of ours that talk to each other write every function three times: the function, a route that takes its arguments out of a URL and a JSON tree and puts its result together as text, and a call that does the reverse.

**Evidence.** The core of BlueScreen has 112 routes; 393 places in it read or write JSON by hand, and its page calls it in 150 places through one helper and in some 20 past it. A misspelt field is found by nobody: `base.text_at(b, "mesage")` is `""`. The terminal has a small protocol of its own in JSON texts beside binary messages, `{"i": keys}`, `{"r": [80, 24]}`, `{"ready": ...}`, written once in Lychee and once more in the page.

## What exists

| | Types come from | Versions | What it lacks for us |
|---|---|---|---|
| gRPC, Protocol Buffers | `.proto` files, generated code | numbers that people give to fields; tools such as `buf breaking` compare files | a second language, generated files, HTTP/2; a browser needs a proxy |
| Cap'n Proto | `.capnp` files, generated code | numbers again | the same; its calls can carry functions, as ours do |
| tRPC | the types of the server, in TypeScript | nothing: both sides are built together | JSON; the types are gone when the program runs |
| MessagePack, CBOR | nothing: they are smaller JSON | nothing | names of fields travel in each message; no calls |
| Avro | a schema in JSON | the reader gets the schema of the writer and matches fields **by name**; its calls begin with an exchange of hashes | a schema language; nothing is said at build time |
| Candid and Motoko (Internet Computer) | the types of the program | a new interface has to be a **subtype** of the old one, checked before an upgrade | tied to its platform; optional fields there are matched while decoding |

Two halves of what follows are therefore known: Avro's exchange of hashes with fields matched by name, and Candid's subtypes as the rule for upgrades. What we know of no other that has together: no schema, no numbers, no generated file; the record of released versions beside the source, compared at **every** compilation with the place and the text to write; the direction of each value taken into account, so that a field which only old programs *receive* may be added freely; and the same small rule deciding at build time and at the start of a connection.

## The design

The interface is a struct whose fields are functions. That is already Lychee, so there is nothing to learn but four calls:

```
struct Files {
	open fn(str) !Opened
	tail fn(str, fn(Line) !) !                  // a stream to the caller: it gives a function
	shell fn(Size, chan Key, fn(str) !) !       // and one from the caller: a channel
}

wire_serve(8080, Files{open: open, tail: tail, shell: shell})?          // one side

api := wire_use[Files](wire_connect("ws://127.0.0.1:8080/")?)?          // the other
println(api.open("main.lych")?.text)
api.tail("app.log", line => println(line.text))?
```

- **Derived by the compiler**, as `json_encode` is: a function that writes and one that reads each type, one that calls function number i, one that makes the struct for the caller, and the text of the types. This is the only help needed from the compiler: one file in `compiler/check`.
- **A stream towards the caller is a function parameter**: `out(line)?` waits while the caller is behind and fails once he has gone or has had enough. The caller stops it by failing in his function. No thread is needed on either side, so it works on a chip. **A stream from the caller is a channel**, since whoever reads it usually waits for something else too (`select(keys, output)`). The type therefore shows the direction.
- **Where a function runs.** A literal that captures values cannot leave its thread, a rule of the language. So a function with captured state runs in the thread that called `wire_serve`, one call at a time, and state in memory is safe; a named function runs on any of several threads. Nobody gets a silent copy of the state.
- **Bytes.** No names and no tags: fields in their order, ints as 1 to 10 bytes. Below it WebSocket messages on a computer and in a browser, which brings the port of the web server, its TLS and its certificates; on a serial line frames with a checksum.
- **Versions.** Both sides send a hash of the text of their types. When it is the same there is nothing to do. When not, the *caller* gets the text of the other side, compares, and either refuses with the reasons or converts each message between the two layouts. The side that offers never converts, so a chip pays nothing for it, and a server never parses types that a stranger sends.
- `lychee wire release file.lych` writes the types into `file.wire`. From then on every compilation compares.

Not chosen: numbers for fields (one more thing to get wrong, and the names are there), a derive for JavaScript callers (they would need generated code; BlueScreen's page stays with its routes until it is a Lychee program), promise pipelining as in Cap'n Proto.

## What decides

Three endpoints of BlueScreen and its terminal, in Lychee on both sides, against the same over JSON, HTTP and WebSocket. Given up when the tokens of both sides together fall by less than 25%, or when a call on 127.0.0.1 takes longer than one of JSON over a kept connection.

## Result, 25 December 2026

Kept. Both sides of three routes and a terminal took 959 tokens with JSON, HTTP and a WebSocket, written as well as we can, and take 289 with std/wire: 70% fewer. (The code of BlueScreen for the same is longer, since it also does other things there.) A call that carries 100 bytes takes as long as before, 31 to 33 µs against 34 to 37; 20 KB take a fifth, 1 MB a tenth, 40 entries of a map half of the time. A stream of small texts is no faster. The numbers and what they were measured on are in [std/wire](../modules/wire.md).

What changed while building it:

- A function that was quick the last time runs in the thread that reads the connection. Waking another thread took longer than most functions.
- Cancelling from another thread needed a channel, `w.cancel`: a connection holds functions with captured values, which cannot leave their thread.
- Released versions are compared for each interface that a file has, not only for those that the program uses; otherwise `lychee check` of the file with the types said nothing.
- The simulator of the chips asked for the next line of input before it showed the answer to the last one, so no program could talk with it. That was a mistake there.

Not done: opening a serial port on a computer, a chip that calls, callers in JavaScript, a chip with a channel as a parameter.
