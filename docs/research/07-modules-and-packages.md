# 7. Modules and packages

**The problem.** Until 0.10 an import pasted every name of a file into one namespace. Two libraries that both defined `parse` could not be used together (E015), a library could not hide its helpers, and only the standard library had private names (`__`). The rules below were chosen for two things: what a model expects without reading documentation, and how few tokens the common case costs.

**What other languages do.**

- Python: `import x` needs `x.f` everywhere, `from x import f` is plain, and a later import silently replaces an earlier name. `_name` is private by convention only.
- Go: every use is qualified by the package name (`csv.Parse`), and capitalization decides what is exported. Unused imports are errors.
- Rust: `use` brings names in plainly; two glob imports with the same name are an error only where the name is used. A local definition shadows a glob import.
- Zig and Deno: a file is a value or a URL; names are always reached through it.
- Haskell: like Rust, ambiguity is reported at the use, not at the import.

**Rules chosen, and why.**

- **Plain names stay the default.** Most programs import one or two of their own files and never clash. Requiring a prefix everywhere (Go, Zig) would add a token to every call in the common case and break every program written so far.
- **`_name` is private.** It is the convention models already follow from Python, Dart and many codebases, so a model reading `fn _helper` knows what it means. Go's capitalization rule would collide with Lychee's rule that types and variants start with an uppercase letter. The `__` prefix stays reserved for the standard library, as before.
- **`as` gives a prefix when it is wanted.** `import "x" as csv` and then `csv.parse(...)`, `csv.Row`, `csv.Row{...}`, `csv.Num(1)` and `csv.Num(v)` in a match arm. This is Python's spelling and needs no new keyword. Names of an aliased file are not also available plainly, so a reader sees at each use where a name comes from.
- **A clash is an error where the name is used, with the fix in the message.** Reporting at the import (as the old E015 did) would make adding a function to a library a breaking change for programs that never call it. Reporting at the use, as Rust and Haskell do, keeps those programs working and puts the error on the line the model is editing. The fix names the second import and writes the `as` form out: `import one of them with a name: import "b.lych" as b, then write b.parse`.
- **A file's own definition wins over an imported one.** This is the rule the compiler already had for the standard library: a program may define its own `split`, its code calls it, and the library keeps calling its own. Making imports behave the same way leaves one rule to learn instead of two, and it is what Rust does for glob imports. A silent shadow could surprise a reader, but the definition is in the same file, which is where the reader already is.
- **Imports pass on their names.** A file sees what its imports import (without `as`). This keeps old programs working, lets a library be split into several files behind one main file, and matches what `lychee summary` shows for that main file. A file that wants to keep a helper file to itself imports it with `as` or names its helpers with `_`.
- **Method calls look in the receiver's file.** `row.width()` finds `width` among this file's names first, then among the public functions of the file that defines the type of `row`. It removes the prefix from the most common calls on values of an aliased library, the way methods work in most languages, without adding methods to the language.
- **Standard names are visible everywhere and cannot be aliased.** They are a fixed set that the model already learned from the specification; prefixing them would only cost tokens.

**Implementation.** The loader gives a name defined in several user files an internal name per file (`parse@3`); the main file keeps its names, so programs and the code generator see no change. Each file gets a table from the names it may write to internal names; the checker consults it wherever a name is resolved (identifiers, calls, struct literals, types, aliases and method calls) using the file of the expression, so generic functions keep the scope of the file that defines them. Messages and printed values show names as written. The self-hosted checker follows the same tables and gives the same messages.

**Packages.** The aim was the smallest system that is reproducible and safe, since every concept costs a model tokens.

- **No registry.** A package is its git URL, as in Go and Deno: `import "github.com/user/repo"` (its `lib.lych`) or `".../repo/x"` (its `x.lych`). A registry needs accounts, names and moderation, and git hosting already gives all three.
- **Versions live in `lychee.mod`, not in import lines.** Writing a version in every import (Deno) repeats it in every file and makes an upgrade an edit of many files; one line per package in the manifest is the cheapest in tokens.
- **The lock pins a commit and a content hash.** A tag can be moved; a commit cannot, and the SHA-256 of the files catches a cache changed on disk or a history that was rewritten. The hash covers the file contents and paths only, so a clone and a GitHub archive of the same commit give the same hash (both tested), and line endings are kept as committed.
- **Builds never use the network.** Only `lychee add` and `lychee get` download. A build reads the cache, checks the hash of each package it imports, and stops with E002 and the fix `lychee get` when something is missing or different. This makes builds reproducible and lets an agent work offline once the cache is filled.
- **No code runs at install time.** There are no install scripts or build hooks, and `git clone` runs none of a repository's hooks. This removes the most common way attacks enter through packages (TODO 19.9).
- **Packages a package needs are locked too.** Each package's own `lychee.mod` lists its requirements; when two need different versions of the same package the newer one is kept, which is close to Go's minimal version selection for the usual case and needs no solver.
- **Downloads use tools already on the machine.** `git` when installed; for github.com without git, the archive over HTTPS with curl, or PowerShell on old Windows, and `tar`. The compiler stays free of network and archive code.

**Not done.** `lychee remove` and pruning of packages no longer needed, a check that warns when a new version removes or changes a public function (TODO 6.6), `lychee audit` (TODO 19.9), and signatures of releases.
