# Several files, packages, existing projects

## An existing project

- Read by name, not whole files: `lychee context late_fee Rental` prints the source, the types and signatures used, the users and the tests. `lychee summary main.lych`, or of a directory that is a package, prints all types and signatures without bodies: read it first.
- Change by name, all changes of a task in one request, which also checks them and runs the tests that reach them:

```layout
lychee edit --test <<'END'
fn late_fee(r Rental) int {
	return 0
}
@pay
-	old := 1
+	new := 2
@file billing.lych
fn is_new(r Rental) bool { return true }
@rename Rental.start begin
END
```

  A whole definition replaces the one of its name or, after `@file`, is new. `@NAME` changes lines inside one. `-` is the old line, `+` the new one, a space before one that stays. The answer is `ok` or the errors, each with its fix; then send only the correction. `@delete`, imports and the rest: `lychee spec edit`.
- `lychee test DIR` runs the tests of a directory, `--only TEXT` those with that in the name, `--own` those of the files named and not of their imports, `lychee test --changed HEAD` those that reach what you changed, `--coverage` lists the lines that no test ran.
- Before you hand over, and to judge a change of another: `lychee review HEAD main.lych`. It lists files, hosts, programs and variables that the program can reach now and could not at that commit, altered tests, and changed lines that no test ran (exit code 1). Name those you meant, test or take out the others.
- `lychee fmt FILE` puts a file in the usual layout, `lychee fmt --check .` only reports.
- `lychee check --json main.lych` gives errors as JSON lines, with `edits` to apply from the last to the first.

## Several files

`import "store.lych"` adds the public names of a file, without a prefix; files may import each other. `import "store.lych" as store` gives `store.load()`, `store.Item{...}`. Once parts need prefixes, give each a directory and import that; it is a package:

```layout
main.lych               import "stock"        stock.take(i, 2)?  stock.Item{...}  i.is_low()
stock/item.lych         struct Item { ... }   fn is_low(i Item) bool { ... }
stock/take.lych         fn take(i Item, n int) ! { ... }      sees Item without an import
stock/take_test.lych    test "take" { ... }                   left out by the import
orders/order.lych       import "../stock"     paths start at the file that imports
```

- `_name` is private to its file, in a package to the package.
- A variable called `stock` hides the package `stock`.
- A file with `main` is never part of a package.

## Libraries of others

A package is a git repository; there is no registry. `lychee add github.com/user/repo@v1.2.0` pins one in `lychee.mod` and `lychee.lock`, `import "github.com/user/repo"` uses it, `lychee get` fetches what the lock names. Do not edit the lock. Ask the user before you add one.

## A new project

For a small program write your own file. `lychee new cli mytool` (also `api`, `site`, `worker`) makes a directory with a working program, tests and notes for agents.

`lychee mcp` offers `spec`, `summary`, `check`, `test` and `run` as tools over MCP, for an agent without a shell.
