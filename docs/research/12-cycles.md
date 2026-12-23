# 12. Values that refer to each other

**State then:** cycles were never freed, so a server that runs for months could leak.

**Who makes them:** lists with links in both directions, trees whose nodes know their parent, graphs, and function values stored in the object that they hold (observers, buttons).

| Way | What it costs others | Verdict |
|---|---|---|
| `weak` fields | nothing | One more thing to learn, and a leak wherever it is forgotten |
| A region for each request | a check or a copy of all that outlives it | [Section 2](02-memory-management.md) has why not |
| More compile errors | nothing | Refuses programs that are right |
| A search that starts from suspects | nothing, when the types say that no cycle is possible | Built |

**The types decide.** A new object refers only to older ones, so closing a cycle takes a write into an object that exists. A type counts only when it reaches itself and the program has such a write between two types on the way. A write into an object that nothing but a local has seen yet closes nothing, which takes out parsers of trees. 60 programs of `examples`, `docs/bench` and `docs/problems` came out as the same bytes as before for Windows, Linux and ARM64, and so did the 40 and 31 of them that build for WebAssembly and for each chip.

**The search.** Trial deletion (Lins 1992; Bacon and Rajan 2001) goes over everything three times. The first version did, and the compiler took 40% longer to build itself. What is built finds strongly connected components in one pass (Tarjan 1972, Pearce 2016). It runs in steps of 4096 references and may be wrong: a group is freed only after its references are counted again in one go, and found to be all from inside.

**Measured** on 23 December 2026 on a Ryzen 5 5600GT with Windows 11, in use by others. "Before" never freed the cycles.

| Program | Before | After |
|---|---|---|
| 1,000,000 requests that leave 4 objects in a cycle | 0.2 s, 618 MB and growing | 0.8 s, 12 MB |
| The same beside 100,000 users that stay | 0.2 s, 637 MB | 1.5 s, 159 MB |
| List of a million nodes, both directions, built four times | 51 ms, 133 MB | 501 ms, 146 MB |
| Search tree, 5 times 100,000 insertions (no cycle in it) | 102 ms, 6.6 MB | 198 ms, 16 MB |
| Graph of 100,000 nodes and 400,000 edges, 5 times | 113 ms, 61 MB | 539 ms, 71 MB |
| The compiler builds itself (its trees could have cycles) | 638 ms | 694 ms |
| The compiler checks itself | 175 ms | 216 ms |

The longest pause was 14 ms, for one group of a million objects, and 0.3 ms for a server with small ones.

**Proof.** [cycles_random.lych](../../tests/cycles_random.lych) builds and cuts graphs of all kinds of values beside a model. `tests/tools/fuzz_cycles.py` runs it with searches that take steps of a single reference, in the checking interpreter too, and with planted errors.
