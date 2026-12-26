# std/args

The arguments of a command-line tool as a struct or an enum. The usage text is what `--help` prints, and also what decides which arguments there are.

```
struct Options {
	files []str
	out ?str
	port ?int
	verbose bool
}
o := args_as[Options]("wc FILES... [-o|--out FILE] [--port N] [-v|--verbose]")
```

```
enum Command { Add(str) List Done(int) Build(BuildOptions) }
match args_as[Command]("todo add TEXT | todo list | todo done N | todo build FILE [--release]") {
	Add(text) { ... }
	...
}
```

| In the usage | Means | Field |
|---|---|---|
| `FILE` | a value by its place | `file` |
| `[DIR]` | one that may be left out | `dir ?str` |
| `FILES...`, `[FILES...]` | one or more, any number | `files []str` |
| `[--dry-run]` | an option without a value | `dry_run bool` |
| `[-o\|--out FILE]` | with a value: `-o x`, `--out x`, `--out=x` | `out ?str` |
| `[--tag T]...` | may be repeated | `tag []str` |
| `--key FILE` | has to be given | `key str` |

- Usage is read up to its first empty line; what follows is only printed, for help on each option. Commands are separated by ` | ` or stand on lines of their own. `build-all` is the variant `BuildAll`; a command with options takes a struct.
- Numbers, floats and bools are read from their text. `--` ends the options; `-` and `-5` are values.
- Options may stand before the command, in the usage and in the arguments: `queue --db PATH add TEXT | queue --db PATH list`. Each line names all the options of its command.
- Wrong arguments print `todo: N: expected a whole number, found "x"` and the usage of that command, or without one the names of the commands, to standard error, and end the program with code 2. `--help` and `-h` print the usage and end it with 0.
- `args_parse[T](usage, list) !T` does the same for a list, with an error instead of an end: for tests.
- `lychee run tool.lych --out x` and `lychee run tool.lych -- --out x` are the same: `run` and `profile` take a `--` right after the file away. The built program gets every word, so there a `--` ends the options.
- Usage and struct have to name the same things. When they do not, the program stops at its first run with a message that names the field.

There are no joined short options (`-xvf`, `-O2`) and no numbers for exit codes other than 2.

Measured with tiktoken's o200k_base: a file list and one option take 34 tokens instead of 143 by hand, three options with types 75 instead of 193, and the `main` of a to-do tool with five commands 250 instead of 302.
