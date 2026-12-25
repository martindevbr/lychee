# Notes for coding agents

{{about}} It is written in Lychee, a compiled language you may not know.

1. Run `lychee spec` first and read all of it: it is the whole language. `lychee spec http db` shows how to use modules. Leave `lychee spec full` alone: it is long.
2. Write the whole change at once: a wrong guess costs one line of error, which ends with `fix:`. Apply that text as written.
3. Try it with one command: `lychee test main.lych && lychee run main.lych`. Both check first. `lychee test main.lych --only TEXT` runs some tests, `--coverage` lists the lines without one.

`lychee summary main.lych` prints the types and signatures of a file without the bodies: read it before the file. In a larger program, `lychee context NAME` and `lychee edit` read and change it by name: `lychee spec edit`. `lychee doc sort_by` says what a library function does. `lychee check --json main.lych` gives the errors as JSON lines, with `edits` ready to apply.
