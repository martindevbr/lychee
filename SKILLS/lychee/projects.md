# Several files, packages, existing projects

## An existing project

- `lychee summary main.lych`, or of a directory that is a package, prints types and signatures without bodies: read it before the files.
- `lychee test DIR` runs the tests of a directory, `--only TEXT` those with that in the name, `--coverage` lists the lines that no test ran.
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
