# 2. Memory management

**State:** memory is allocated and never freed.

**Finding that changed the plan.** The roadmap used to say "scoped arenas with escape checking". The review argues against that for this language:

- A server's state changes one entry at a time, while an arena frees a whole scope. Storing request data in a long-lived map either fails an escape check or is copied into an outer arena that grows as keys are overwritten.
- The MLKit retrospective (Tofte and others) reports exactly this class of space leak for region inference, to the point that a region profiler and later a garbage collector were added.
- Go put its arena package on hold because arenas "compose poorly with the language and standard library".
- Rust-style ownership would break Lychee's shared references and would bring back the kind of compile error that models repair poorly. RustAssistant and SafeTrans report about 74% success on fixing borrow errors.

**Decision: reference counting placed and mostly removed by the compiler**, in the style of Lobster and Perceus, with arenas kept only as a hidden optimization for values that never escape.

- The programmer writes nothing. Memory is freed when the last reference goes away.
- Counts are not atomic. Threads came later, but they share nothing (section 4), so this still holds. Parameters are borrowed with no count change unless a whole-program summary shows the callee keeps them. The last use of a local is a move.
- Lobster's author reports that this removes about 95% of count operations with no annotations. That figure is the author's own and has to be measured here.
- Cycles are not freed. A store that provably creates a cycle is a compile error whose fix is to link by index, and test runs report leaked objects with their allocation site.

**Done in 0.4:** the first step. Every object has a count, the compiler releases values at the end of blocks, on overwrite and on every early exit, the allocator reuses freed blocks, and `lychee test` reports objects that were never released. A server that used to grow without bound now stays at a constant size under load. No count operation is removed yet.

**Order of work:** allocator with size classes, counts and free functions, with a leak count in `lychee test`; then removal of redundant counts; then cycle reporting; then hidden regions and reuse of freed blocks; then the microcontroller specifics (deferred frees, fixed pages, peak heap report).
