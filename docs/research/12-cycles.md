# 12. Values that refer to each other

**State then:** cycles were never freed, so a server that runs for months could leak, and the compiler refused the plainest ones.

**Who makes them:** lists with links in both directions, trees whose nodes know their parent, graphs, and function values stored in the object that they hold (observers, buttons).

| Way | What it costs others | Verdict |
|---|---|---|
| `weak` fields | nothing | One more thing to learn, and a leak wherever it is forgotten |
| A region for each request | a check or a copy of all that outlives it | [Section 2](02-memory-management.md) has why not |
| More compile errors | nothing | Refuses programs that are right |
| A search that starts from suspects | nothing, when the types say that no cycle is possible | Built first, too dear for the others |
| A search that goes through the heap | the same | Built |

**The types decide.** A new object refers only to older ones, so closing a cycle takes a write into an object that exists. A type counts only when it reaches itself and the program has such a write between two types on the way. A write into an object that nothing but a local has seen yet closes nothing, which takes out parsers of trees. 61 programs of `examples`, `docs/bench` and `docs/problems` came out as the same bytes for Windows, Linux and ARM64 as from a compiler without all this, and so did the 41 and 32 of them that build for WebAssembly and for each chip. That includes the names in the trace table: a function whose name several files use has the number of its file there (`parse@23`), and the four files of the collector do not count. Any other file that std gets moves these numbers.

**Why not suspects.** Lins (1992) and Bacon and Rajan (2001) note each object that loses a reference and keeps others. That took a call for each reference let go of: 48% more time for a search tree that has no cycle, before anything was searched, and twice the time with it. So nothing is noted. A search finds the objects by going through the pages of the heap, and its last step alone decides what is freed: each object of a group must have all its references from inside. This needs no word from the program about what it changes meanwhile.

**An address is only an address.** The search keeps addresses from one step to the next, and in between the block may get an object of any other type. The first version trusted the type, and a program that dropped nodes and made enum values in their place ended with an invalid access. So one function says what is at an address now (`__cyc_live`), and everything asks it. That the block itself is still there is the one thing that is promised.

**After a stack overflow no search runs.** What an object in use refers to is in use as well: the search relies on it, and it is so wherever memory is asked for. A stack overflow comes at any call, also in the middle of freeing, and when a server catches it, objects freed by half stay behind that look like live ones. So the first thing that such an error does is to end all searches in that thread (`__cyc_fault`), for good. A worker of `http_serve` hands over to a new one, with a new heap, once its own has grown by half or 64 MB. Other errors are checks, which stand where objects are whole.

**When.** Only where the heap takes memory. Each time that it has grown by half, 32 objects picked at random are looked at with their 48 nearest neighbours, which finds small cycles for some 100 microseconds. When some of them are garbage a search of everything follows, and then one for each time that as much memory was handed out as is in use. Without a sign there is one at 64 MB, and again when the heap has doubled, or grown by more each time that nothing was found. Such a search first counts, and then follows 64 objects up to who holds them. When all are held it stops there, after about a third of the work.

**Measured** on 23 December 2026 on a Ryzen 5 5600GT with Windows 11, in use by others. "Without" never frees a cycle.

| Program that leaves none | Without | With |
|---|---|---|
| Search tree, 5 times 100,000 insertions | 99 ms | 99 ms |
| Graph of 100,000 nodes and 400,000 edges | 27 ms | 27 ms |
| Graph of 2,000,000 nodes and 8,000,000 edges | 1,807 ms | 1,889 ms |
| List of a million nodes, both directions | 17 ms | 18 ms |
| **The same of 3,000,000 and of 10,000,000** | **42 and 124 ms** | **85 and 289 ms** |
| The compiler checks itself, and builds itself | 176 and 637 ms | 189 and 681 ms |

The long lists are the dear case: a node of three words is made in 13 ns, so any look at it shows, and the way up to who holds it is as long as the list, so the search cannot stop early.

| Program that leaves cycles | Without | With |
|---|---|---|
| 1,000,000 requests that leave 5 objects each | 0.2 s, 617 MB | 0.6 s, 11 MB |
| 10,000,000 of them | | 7.4 s, 11 MB |
| 10,000,000 beside 100,000 users that stay | | 13.6 s, 102 MB |
| Four lists of a million nodes, one after the other | 52 ms, 133 MB | 267 ms, 173 MB |
| Five graphs of 100,000 nodes | 131 ms, 61 MB | 137 ms, 61 MB |

The five graphs stay below 64 MB and are never searched. The longest pause was 20 ms, for a group of a million objects, and below 2 ms in the other programs.

**Proof.**

| What could be wrong | What looks for it |
|---|---|
| Something in use is freed, or a cycle stays | [cycles_random.lych](../../tests/cycles_random.lych) builds and cuts graphs beside a model, and makes values of other types in all sizes between them; `tests/tools/fuzz_cycles.py` stops for a search at every object, after every single reference, and plants errors. With `--faults` it breaks off freeing at any call, and checks that no search follows a reference to a free block |
| A server goes on after an error in the middle of anything | `tests/tools/fuzz_cycle_errors.py`: random programs with random types that catch runtime errors, stack overflows too, beside a model |
| Memory grows although nothing is lost at the end | `tests/tools/cycles_memory.py`: every size of a block, groups of 2 to a million, with an upper limit |
| The compiler takes a type for one that cannot | `compiler/cycles_tests.lych` with exact answers, `tests/tools/fuzz_cycle_types.py` with random types: what is left behind was missed |
