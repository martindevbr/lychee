# Notes for coding agents

{{about}} It is written in Lychee, a compiled language you may not know.

1. Run `lychee spec` first and read it: it is the whole language. `lychee summary std/db` lists the functions of a module.
2. `lychee check main.lych` reports errors without running.
3. `lychee test main.lych` runs the `test` blocks. Add one beside each function you write.
4. `lychee run main.lych` runs the program.

Every error ends with `fix:`. Apply that text as written and check again. `lychee check --json main.lych` gives the errors as JSON lines, with `edits` ready to apply.
