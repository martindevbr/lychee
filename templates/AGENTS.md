# Notes for coding agents

{{about}} It is written in Lychee, a compiled language you may not know.

1. Run `lychee spec` first and read all of it: it is the whole language. `lychee spec http db` shows how to use modules. Leave `lychee spec full` alone: it is long. For a new program, `lychee start "the task in a few words"` prints a tested one close to it.
2. Write the whole change at once: a wrong guess costs one line of error, which ends with `fix:`. Apply that text as written.
3. Try it with one command: `lychee test main.lych && lychee run main.lych`. Both check first. `lychee test main.lych --only TEXT` runs some tests, `--coverage` lists the lines without one.

`lychee summary main.lych` prints the types and signatures of a file without the bodies: read it before the file. `lychee doc sort_by csv "child process"` says how to use all that you need of the library, in one call. `lychee check --json main.lych` gives the errors as JSON lines, with `edits` ready to apply.
