# Lychee for Visual Studio Code

Language support for [Lychee](https://github.com/martindevbr/lychee), files ending in `.lych`. There is no build step and no npm dependency: the extension is JSON files plus `extension.js`, a small client for the language server that is built into the compiler (`lychee lsp`).

## What it provides

- The language server, started when a `.lych` file opens: errors as you type with their `fix:` text, quick fixes for the mechanical ones, hover with types and doc comments, go to definition (also into imported files and the standard library), completion, signature help, the outline, find references and rename. The full list is in [../README.md](../README.md#the-language-server).

- Syntax highlighting (TextMate grammar): keywords, built-in types, function definitions and calls, `struct` and `enum` definitions, variant names, numbers (decimal, hex, floats, `_` separators), strings with escapes, `${ }` interpolation highlighted as code (nested strings and braces included), character literals, `//` comments, operators, the `!` and `?` of fallible and optional types and error handling, and `test "name"` blocks.
- Language configuration: line comment toggle, bracket matching, auto closing pairs, surrounding pairs, indentation rules.
- Snippets: `fn`, `fnf` (fallible function), `struct`, `enum`, `match`, `for`, `foreach`, `fori`, `formap`, `while`, `ifelse`, `ifopt`, `catch`, `test`, `main`, `import`, `const` and `http` (server loop).
- A problem matcher named `$lychee` for the compiler's diagnostic line format, so errors from `lychee check` show up in the Problems panel.

## Install

Option 1, copy the folder. Copy this directory (`editors/vscode`) to the VS Code extensions directory under the name `martindevbr.lychee-0.2.0`, then restart VS Code.

- Windows: `%USERPROFILE%\.vscode\extensions\martindevbr.lychee-0.2.0`
- Linux and macOS: `~/.vscode/extensions/martindevbr.lychee-0.2.0`

Option 2, package it. From this directory:

```
npx @vscode/vsce package
code --install-extension lychee-0.2.0.vsix
```

The `.vscodeignore` file keeps `test/` and `examples/` out of the package.

## Settings

| Setting | Default | Meaning |
|---|---|---|
| `lychee.path` | `lychee` | The compiler that runs the server, a full path or a name on `PATH` |
| `lychee.server.enable` | `true` | Start the language server; without it only highlighting and snippets remain |

The command **Lychee: Restart Language Server** starts a new server, for example after rebuilding the compiler. If the server stops on its own, the extension starts it again up to three times. Its messages are in the **Lychee** output panel.

## Errors in the Problems panel without the server

With the language server on, errors reach the Problems panel by themselves. A task is still useful for checking files that are not open, or with the server turned off. The compiler prints one diagnostic per line:

```
file:line:col CODE message | fix: hint
```

The `$lychee` problem matcher turns each line into an error at that position. The text after the code, including the `fix:` hint, becomes the message.

Copy `examples/tasks.json` to `.vscode/tasks.json` in your project (or merge its tasks into yours). Then run the task `lychee check (current file)` from Terminal > Run Task, or bind it to a key. The file is:

```json
{
	"version": "2.0.0",
	"tasks": [
		{
			"label": "lychee check (current file)",
			"type": "shell",
			"command": "lychee",
			"args": ["check", "${relativeFile}"],
			"group": "build",
			"presentation": { "reveal": "silent", "clear": true },
			"problemMatcher": "$lychee"
		}
	]
}
```

`lychee` must be on your `PATH`. If you did not install the extension, put the matcher inline instead of `"$lychee"`:

```json
"problemMatcher": {
	"owner": "lychee",
	"fileLocation": ["autoDetect", "${workspaceFolder}"],
	"severity": "error",
	"pattern": {
		"regexp": "^(.+?):(\\d+):(\\d+)\\s+([A-Z]\\d+)\\s+(.*)$",
		"file": 1, "line": 2, "column": 3, "code": 4, "message": 5
	}
}
```

## Tests

`test/test_grammar.py` compiles every regular expression in the grammar with Python's `re`, runs a small TextMate-style tokenizer over sample lines, and tokenizes every `.lych` file in the repository. Run it from the repository root:

```
python editors/vscode/test/test_grammar.py
```

`test/tokenize.js` does the same with the real `vscode-textmate` engine. Its header explains how to install the two npm packages outside the repository.

`test/client_test.js` loads `extension.js` with a stand-in for the `vscode` module, starts the real server and checks diagnostics, hover, definition, references, symbols, rename, an incremental edit, a quick fix, signature help and completion. It needs only Node.js and a built compiler:

```
node editors/vscode/test/client_test.js [path/to/lychee]
```

## Known gaps

- A bare variant name such as `Red` or `Empty` is scoped like a type name, because the two look the same without type information. `Red(` with an argument list, and variants inside an `enum { }` body, are scoped as variants.
- `!` and `?` are recognised as fallible or optional markers in function signatures, function types and `?Type` annotations. Elsewhere `!` is the logical not and `?` is the error pass-up operator.
- Local variable names are not scoped, only declarations that follow `var`, `const`, `global` and `catch`.
- The accepted alternative forms listed in the reference (`let`, `->`, `x.f()` and so on) get ordinary highlighting but no special treatment.
- Strings that stay open at the end of a file are not reported.

## License

MIT.
