# Command-line tools

One or two plain arguments: `args()` as in [SKILL.md](SKILL.md). Options or commands: std/args, where the usage text decides what there is, `--help` prints it, and wrong arguments end the program with code 2 and a message.

```lychee
import "std/args"
import "std/fs"

const FILE = "skill-todo.txt"
const USAGE = "todo add TEXT [--tag T]... [-d|--due DATE]
todo list [--all]
todo done N"

struct AddOptions { text str  tag []str  due ?str }          // --due DATE is `due`, --dry-run is `dry_run`

struct ListOptions { all bool }

enum Cmd { Add(AddOptions), List(ListOptions), Done(int) }    // the names of the commands; options need a struct

fn run_cmd(c Cmd) ! {
	match c {
		Add(a) { append_file(FILE, "${a.text}\t${join(a.tag, ",")}\t${a.due or "-"}\n")? }
		List(l) { println(read_file(FILE) or "nothing", l.all) }
		Done(n) { if n < 1 { fail "no task ${n}" } }
	}
}

fn main() {
	run_cmd(args_as[Cmd](USAGE)) catch e {
		eprintln("todo: ${e}")
		exit(1)
	}
}

test "commands" {
	match args_parse[Cmd](USAGE, ["add", "milk", "--tag", "shop", "--tag=now"])? {
		Add(a) { assert a.text == "milk" && a.tag == ["shop", "now"] && a.due == none }
		else { assert false }
	}
	assert error_of(run_cmd(Done(0))) == "no task 0"
}
```

Without commands: `struct Opts { files []str  out ?str  verbose bool }` and `o := args_as[Opts]("wc FILES... [-o|--out FILE] [-v|--verbose]")`.

- **Trying it:** `lychee run main.lych add milk --tag shop`, also with a `--` after the file.
- **Exit codes:** an error that leaves `main() !` prints `error: message` and gives 1; a trap (index, missing key, overflow, assert) gives 2 and a trace. Results go to standard output, all the rest to `eprintln`.
- **Input:** `lines(read_all())`, or `while line := read_line() { }` to answer before the input ends.
- **Files:** `write_file` replaces the whole file. Where half a file would hurt, `replace_file(path, data)?`. `list_dir(path)?` gives names without the path, `read_dir(path)?` entries with `name kind size time`; for all below, call yourself again where `is_dir(path)`. `make_dir(path)?` makes those above it too and is fine when it is there. `file_exists` is for files.
- **Directories and paths:** `copy_file(a, b)?`, `copy_dir(a, b)?`, `delete_tree(dir)?` (all that is in it, never through a link), `make_temp_dir()?`. `path_join(dir, name)`, `path_parent path_name path_ext path_normalize`, with `/` on every system.
- **Other programs:** `r := run(["git", "status"])?` fails only when it cannot start: look at `r.code`, `r.out`, `r.err`. `run("a | b")` goes through the shell, so never with text from outside. Time limits, a directory, programs in the background: `lychee spec threads proc`.
- `lychee build main.lych -o tool` writes one executable without dependencies, `--target linux` or `windows` from either system. `embed("file.txt")` puts a file into it.
