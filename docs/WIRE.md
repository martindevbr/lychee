# The bytes of std/wire

What crosses between two programs that use [std/wire](modules/wire.md), written down so that others can implement it. The version of this document is 1, the last byte of the greeting. [tests/wire_format.lych](../tests/wire_format.lych) checks every vector in here; [tests/tools/wire_pairs.lych](../tests/tools/wire_pairs.lych) has a second implementation of what a caller on a serial line needs, in 60 lines.

Nothing here encrypts, signs or asks who is there. Over a network it runs inside TLS (`wss://`, from std/tls), and a server decides who may connect before it accepts the WebSocket. The checksum of a serial line finds noise, not attackers.

## Interfaces

One side **offers** functions, the other one **calls** them. Both know an interface: a list of functions with parameters and results, in an order. Function 0 is the first one.

Its **text of types** says what the bytes mean. It has one line per type, joined by one line feed, the interface first and then every struct and enum in the order in which the text before names them:

```
struct Api{get fn(int) !P;watch fn(fn(int) !, chan str) !}
struct P{x int;y ?str}
```

```
text    = line { LF line }
line    = "struct " name "{" [ name " " type { ";" name " " type } ] "}"
        | "enum " name "{" variant { ";" variant } "}"
variant = name [ "(" type { ", " type } ")" ]
type    = "int" | "float" | "bool" | "byte" | "str" | name
        | "[]" type | "?" type | "map[str]" type | "map[int]" type
        | "chan " type | "fn(" [ type { ", " type } ] ") !" [ type ]
```

There are no other spaces. A name has letters, digits and `_` and does not begin with a digit. Functions stand only as fields of the first struct (there also as `?fn...`, a function that may be missing) and as its parameters; channels only as its parameters. A function given as a parameter has no result. The **hash** of an interface is FNV-1a with 64 bits over the bytes of this text: for the one above `cbbb9c2364520e5a`, least significant byte first.

## Values

The bytes of a value have no names and no types in them.

| Type | Bytes | Example |
|---|---|---|
| size | an unsigned number, 7 bits a byte, the lowest first; bit 7 is set in every byte but the last | |
| `int` | the size of `n * 2` for `n >= 0`, of `-n * 2 - 1` otherwise, taken as 64 bits without sign | 0 `00`, 1 `02`, -1 `01`, 63 `7e`, 64 `8001`, 300 `d804`, the largest `feffffffffffffffff01`, the smallest `ffffffffffffffffff01` |
| `float` | 8 bytes of IEEE 754, the lowest first | 1.5 `000000000000f83f` |
| `bool` | 0 or 1 | true `01` |
| `byte` | itself | 200 `c8` |
| `str` | its length in bytes as a size, then the bytes, UTF-8 as a rule | "é" `02c3a9` |
| `[]T` | how many, as a size, then each one | `[1, -1]` `020201`, the bytes "ab" `026162` |
| `map[K]T` | how many, then key and value of each, in the order of the map | `{"b": 1, "a": 2}` `02016202016104`, `{-3: true}` `010501` |
| `?T` | 0 for none; 1 and the value | |
| struct | its fields in their order; one byte 0 when it has none | `P{x: 1}` `0200`, `P{x: 1, y: "z"}` `0201017a`, `Empty{}` `00` |
| enum | the number of the variant from 0, as a size, then its values | for `enum E { A B(int, str) }`: `A` `00`, `B(5, "q")` `010a0171` |

A value has exactly one form, and a reader refuses the others: a number with a needless last byte 0 or with more than 64 bits, a `bool` that is neither 0 nor 1, a key that comes twice, a variant that does not exist, bytes that are left over. Every item takes at least one byte, so a reader refuses a count larger than the bytes that are left **before** it reserves memory. A struct without fields is that one byte and no other. Values may be 64 deep inside each other, where lists, maps, optionals and variants with values count; between two versions there may be 1000 structs around a value besides.

## Messages

A message has at most 16777216 bytes and travels whole: as a binary message of a WebSocket, or as a line (below).

**Greeting.** The caller sends `4c 57 01` ("LW" and the version) and the hash of its text of types, 11 bytes. The other side answers with the same 11 bytes for its own, then the number of functions that it leaves out as a size and the number of each one, then its text of types as a `str`, which is empty when the two hashes are the same. The answer is the only message with a text of types: the side that offers never reads one. When the types differ, the caller decides whether they fit (below), and closes the connection if they do not.

After that each message begins with a byte for its kind and a size `id`, the number of the call, chosen by the caller: from 1 on, each one larger than the last.

| | Kind | From | After kind and id |
|---|---|---|---|
| call | 1 | caller | size: the function; size: milliseconds until nobody waits any more, or 0; the parameters in their order, without those that are functions or channels |
| item | 2 | both | size: the parameter, from 0; size: its number; the values that the function is called with, or the value for the channel |
| end | 3 | caller | size: the parameter, a channel that is closed; size: its number |
| cancel | 4 | caller | nothing: nobody waits for this call any more |
| more | 5 | both | size: the parameter; size: the bytes that there is room for again |
| done | 6 | offers | when the function takes functions, size: how many items it sent; the result, or nothing when the function has none |
| failed | 7 | offers | the error, as a `str` |

**Numbers.** The items of a call count from 0, all its streams together, in each direction by itself; an *end* counts like an item. A number that does not follow means that a value was lost: the caller ends the call with an error and a *cancel*, as he does when *done* tells another count than he has got, and the side that offers ends the connection.

Every call ends with one *done* or *failed*, unless it was cancelled; what still comes for a cancelled call is dropped. Calls may overlap, and answers come in any order. A message of a kind that is not listed, for a function that does not exist, or with a wrong form ends the connection; a function that is left out is answered with *failed*.

**Room.** Each function or channel among the parameters is a stream with room for 65536 bytes at first. An item takes the length of its whole message and 32 more. While the room is above 0 an item may be sent, whatever its size, so the room can fall below 0; otherwise the sender waits. The receiver gives room back with *more* for what has been used, best when half of it is, and always all that was used, which after a large item is far more than 65536. The room never rises above 65536, whatever *more* says. Whoever sends an item without room is cut off.

## Lines

On a serial port, and between programs that have each other's standard input and output, a message is a line: the byte 2, the message and its checksum with some bytes replaced, a line feed. The checksum is CRC-16/CCITT-FALSE (polynomial 0x1021, start 0xFFFF, `123456789` gives 0x29B1) over the message, its high byte first. In message and checksum the bytes 2, 4, 10, 13 and 16 are sent as two: 16 and the byte plus 64. The greeting for the interface above is `024c5701cbbb9c2364520e5a4eff0a`.

A line without a byte 2 is text for people, so a device may still print. Text before the last byte 2 of a line is ignored. A line with a wrong checksum is ignored too. So a message can be lost: a value is missed by its number, and a call or an answer by the limits of the caller, one for a call without streams and one for how long nothing may come for a call with streams. He then sends *cancel*, and again before each of his next calls, three times at most, until *done* or *failed* comes for it: a device that waits for room would wait for ever if the first one was lost.

## Other versions

The caller compares its interface with that of the other side by name; the order of fields, variants and functions does not matter, nor do the names of types. What one side sends (`w`) has to be readable as what the other one reads (`r`):

| | Fits when |
|---|---|
| the same basic type | always |
| `byte` read as `int`; `byte` or `int` read as `float` | always (a large `int` loses its last digits) |
| `T` read as `?U`; `?T` as `?U`; lists, maps | `T` fits `U`; `?T` never fits `U` |
| struct | each field that is read is sent and fits, or is `?U` and then none; other fields sent are skipped |
| enum | each variant that can be sent exists with as many values, which fit, or the reader has a variant `Unknown` without values |
| parameters | those of the caller fit those of the function; parameters that only the function has are `?U` |
| results, streams to the caller | what the function gives fits what the caller reads |
| functions | each function of the caller is there, or is `?fn` in the caller |

If all fit, the caller turns each message that it sends into the layout of the other side and each one that it gets into its own. The same rule decides at build time, against the types of released programs.
