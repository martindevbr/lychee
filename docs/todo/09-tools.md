# 9. Tools

## 9.1 Debugger support (P2, L)

**In short:** when a program misbehaves, the only tool is `println`.

**Underneath:**
- Emit debug information: PDB or CodeView for Windows, DWARF for Linux. Then standard debuggers (WinDbg, Visual Studio, gdb, lldb) can show source lines, variables and stacks.
- A first step is stack traces with function names and lines when the program stops on an error.

**First step done** (after 0.10). Every executable carries a table of its functions (code range, frame size, prologue, the line of each call), and a runtime error prints the calls that led to it, read from that table with no cost while the program runs. Functions that were inlined show under their caller's name. Debug information for debuggers (PDB, DWARF) is still to do.

## 9.2 Profiler (P3, M)

**In short:** see where a program spends its time.

**Underneath:** sampling the instruction pointer with a timer and mapping it back to functions, or emitting perf maps on Linux. It also guides the speed work in section 2.

## 9.3 `lychee fmt`, `lychee doc` and test tools (P2, M)

**In short:** there is no formatter command, no generated documentation, and the test runner has no filters, coverage or benchmarks.

**Underneath:**
- `lychee fmt` from the formatter already written in `compiler/fmt.lych`.
- `lychee doc`, which turns the `//` comments above functions into pages; `lychee summary` is already a start.
- Test filters by name, code coverage, property-based tests (random inputs) and a `bench` block that times code the way `test` checks it.

## 9.4 Compile speed for big projects (P3, M)

**In short:** each build compiles everything from scratch. That is fast today because programs are small, but it will not scale.

**Underneath:** cache the checked and lowered form of each module, keyed by a hash of its source and of what it imports, and rebuild only what changed. Parallel compilation of functions is possible because they are independent after checking.

## 9.5 Language server: formatting and workspace search (P3, M)

**In short:** the editor cannot format code or search symbols across the project.

**Underneath:**
- Port the formatter from `compiler/fmt.lych` into the Rust compiler, or run it through the self-hosted compiler.
- Index all files of a project for workspace symbols and references.
- Recheck only what changed, so big files stay fast (40 to 80 ms today for the largest).

---
