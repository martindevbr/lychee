# 14. Optimizations found by search

**Problem:** each rule of the optimizer was written because somebody saw a slow program. Nobody knows which ones are missing, and a wrong one gives wrong results in silence.

**What exists.** Massalin (1987) searched all short programs of a machine. Bansal and Aiken (2006) made a table of rules out of such a search. STOKE (2013) picks changes at random and proves the result. Souper (Sasnauskas and others, 2017) takes sequences from the intermediate form of LLVM and asks a solver; building LLVM with it found some 7,900 different ones, for a compiler 4.4% smaller and about 2% slower. Alive2 (2021) proves the rules of LLVM that people wrote. Hydra (2024) turns found cases into rules for many constants. LLVM and gcc keep hundreds of rules by hand. Nothing of the method here is new. What differs is the size: the harvest, the search, the solver and the check of its proofs are 2,800 lines of Lychee without another program, and checks that stop a program are part of what a sequence means.

**How it works** (`tools/superopt`, run by hand, never by a build):

1. `count` builds a program with a counter in each block. `harvest` cuts out trees of up to five operations with up to four inputs and weighs them by how often they ran. What else reads a step is part of the text, since such a step stays.
2. `search` tries each form with one or two operations, first on values that include the edges, then by a proof. A pair that differs gives new values for the test. The proof puts both forms into single bits and asks a solver (after MiniSat) for an input where result or stop differ. Its answer "there is none" comes with the clauses it learned, and a second program of 100 lines checks these. What gets no answer after 60,000 conflicts is dropped.
3. `general` makes constants into letters, looks for a condition on them, and forgets facts about inputs that the proof does not need. Each step is proved again.
4. Each rule is then left out once, and what does not show in the instructions of a real program goes. The rest is written by hand in `compiler/opt/found.lych`. A first version kept the rules as a table with 370 lines that applied it, which is much for three rules; by hand they are 80 lines and give the same number of instructions.

**What ordinary rules bring: little.** 4,300 sequences of this compiler, ten benchmarks and BlueScreen, a desktop program of 275 files, gave 51 rules. 19 of them have fewer instructions, no checked operation and need no fact that costs time to find. Three of these show in a real program, and only they are in the compiler:

| Rule | Where it shows, by leaving it out |
|---|---|
| `(and (sar a B) C) -> (shr a B)` where C only takes away copies of the sign | `trees` 2.2%, the compiler 0.4%, BlueScreen 0.2% |
| `(and (sar (and a B) C) D) -> (shr (and a B) C)` where D changes nothing | `words` 0.4% |
| a branch on `(a == b) != 0` is one on `a == b` | `words` 0.3%, the compiler 0.1% |

The other sixteen changed less than the 0.1% by which `words` moves on its own, or nothing: later passes did the same.

**The more useful proofs are about ranges.** A wrong range takes a check away in silence. What the ends of operands say about a result, a test or a sum therefore stands in one file, `compiler/opt/limits.lych`, without loops or lists. `claims.lych` proves it by following that code as the compiler lowers it, with operands of which nothing is known (`follow.lych`):

| Claim | How far |
|---|---|
| The result of an operation lies within the ends that `of_two` and `of_one` give, or the program stops | All 64-bit ends and values, for `+ - & \| ^ min max %` and comparisons; shifts by each amount from 0 to 63 |
| An addition, subtraction or product that `bounds_fit` lets through never overflows | The same |
| What a test that held says of its left side (`least`, `most`), and when a test is settled (`settled`) | The same, for each comparison |
| `x + off < length`, and the steps by which `less` gets there | The same |
| Division by a constant without the step that rounds toward zero | The code that `strength` makes for 9 divisors, and for 8 powers of two |
| The rules of `found.lych`, masks that do nothing, `lea` for `x * 3`, `* 5`, `* 9`, a mask with a test of 32 bits | All values |

Two facts of arithmetic are taken for granted there, since a solver for bits has no short proof of them: a product lies between the products of the ends, and division by the same positive number keeps the order. All claims together take half a minute. Hard ones are proved in steps, each a clause that the checker sees too: `the ends of sub` went from 109 seconds to one, those of a checked product from 76 to 7. `claims_tests.lych` also changes the code in six ways and sees that the claims fail.

**What no proof covers:** that `bits.lych` means by an operation what the processors do (a test compares each with the machine on random values and the edges); which write of a register a pass looks at, whether a value is still the same there, and the order in which ranges in circles are looked at again; the length that `reuse` remembers of a new list; and the choice of machine instructions in `compiler/x64`. That is ordinary code with tests and random programs.

**What the list of misses brings: more.** Many of the finds were no rule but a hole in a pass that was there, and it was better to close it for all cases:

| Find | Cause |
|---|---|
| `(a * 1103515245 + 12345)` with a check, `a` below 2^31 | A range inside a circle was looked at once, before the circle was known, and never again |
| The sign step of a division, for a value never below 0 | Division by a constant did not ask for the range |
| `& 255` of a byte, `x * 3`, a test of a value that `and` just made | The choice of machine instructions |

**Which checks can go.** The same solver answers this for whole functions (`provable`). For each loop it guesses facts about what the turns change (`x >= 0`, `x <= y`), throws away those that the way in or a turn can break, and asks whether a check can fire under the rest (Houdini, Flanagan and Leino 2001). Two cases came out of it that the range pass now does by itself: the index of a list made with `n + 1` elements, and the sum `lo + hi` of a binary search behind the checks of its ends.

| Program | Checks, of all instructions | Of these can be shown never to fire |
|---|---|---|
| The compiler | 4.3% | 0.4% (1.2% not looked at: functions of more than 500 instructions) |
| 16 small loops (`docs/bench/loops.lych`) | 13.4% | 9.4% |
| `numbers` | 11.1% | 0 |
| `trees` | 3.1% | 1.0% |
| `pipeline` | 1.7% | 0.7% |
| `words`, `floats` | 0.9%, 0.1% | 0.1%, 0 |

These are the shares before the change. The rest depends on data: numbers read from a table and used as an index, sums of what a list holds. A proof about one function cannot remove them. Leaving **all** checks out, which is wrong, would save the compiler 3.4% of its instructions and no cycles that could be measured. A processor runs a check that never fires beside the rest.

**Measured** on 25 December 2026 on a Ryzen 5 5600GT with Linux in WSL, one core, in turns with the compiler of develop (95878c97), medians, load 2 to 4 of 12. "Passes" are the ranges and the machine instructions; the last column has the three rules too.

| Program | Instructions, passes | With the rules |
|---|---|---|
| 16 small loops | | -12.0% |
| `pipeline` | -5.0% | -5.0% |
| `trees` | -0.8% | -2.9% |
| `words` | -1.5% | -2.2% |
| `json_typed` | -1.1% | -1.7% |
| `numbers` | -1.5% | -1.5% |
| `floats` | 0 | 0 |
| BlueScreen: its linter and its regular expressions over 2 MB of sources | -0.3% | -0.5% |
| The compiler of before, built by both | -1.2% | -1.7% |
| The same with the work of the new passes in it | | -0.5% |

**Time: nothing that can be shown.** Cycles went down by 1 to 5% for `pipeline`, `numbers` and the small loops, which is hardly more than they move. The linter of BlueScreen took as long as before (3,026 and 3,038 million cycles; 653 and 643 ms on Windows). The first measurements of `trees` had a median 2 to 9% above that of before. With the queue of tests held back and 301 runs of each in turns, that is gone: 202 million cycles before, 203 with the passes, 196 with the rules too, the fastest run 143, 143 and 142. Single runs still differ fourfold, and go with cache misses and wrong guesses at branches; of the latter there are 6% more than before, 25,000 in a run, which is 0.2% of its time if one costs 15 cycles. Building the compiler takes as long as before (medians of 1.29 and 1.26 s). The compiler itself is 0.1% smaller (5,963,264 bytes).

**Two mistakes of our own.** The range pass proves things of an index that counts down by taking for granted that it is below the length. The first version of "a length made as n + 1" carried this over to n, which is one less. The random programs had not met it; reading did, and `compiler/opt_tests.lych` has the case. The step it was wrong in is proved now, but not when it may be used. The second was a note in the emitter of which register the flags belong to, so that `x & 6` with a later `== 0` needed no comparison. A bounds check in between changed the flags and not the note, and a program gave a wrong result in silence. The note is gone: it saved at most 0.02% of the instructions. A mask that only the next branch reads is still one `test`, written together with its jump (up to 0.7% in `words`), and `tests/numbers.lych` compares each kind of mask with each comparison.

**Not done:** facts that hold across calls, sequences with loads and floats, and rules for the other processors: costs are those of x86-64.

Sources: [Souper](https://arxiv.org/abs/1711.04422), [Hydra](https://users.cs.utah.edu/~regehr/generalization-oopsla24.pdf), [MiniSat](http://minisat.se/downloads/MiniSat.pdf).
