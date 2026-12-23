# 9. Tools

## 9.1 Debugger support (P3, L)

**In short:** errors at run time print the calls with their lines, inlined ones included except on chips. Debug information for debuggers (PDB or CodeView, DWARF) does not exist. In doubt: agents work with tests and prints, so this is for people.

## 9.2 Profiler (P3, M)

**In short:** see where a program spends its time: sample the instruction pointer with a timer and map it to functions with the table that stack traces use. It also guides the work of chapter 2.

## 9.4 Compile speed for big projects (P3, M)

**In short:** each build compiles everything. The compiler itself, the largest program there is, builds in 0.6 s, so nothing waits on this yet. Then: keep the checked form of each module by the hash of its source.

## 9.5 Language server: formatting and workspace search (P3, M)

**In short:** the editor cannot format code or search symbols across the project. Give the server the formatter of `compiler/commands/fmt.lych`, index the files of a project, and recheck only what changed.
