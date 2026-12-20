# Editor support for Lychee

| Directory | Editor | What it has |
|---|---|---|
| `vscode/` | Visual Studio Code | TextMate grammar, language configuration, snippets, a client for the language server, a `$lychee` problem matcher for `lychee check`, a sample `tasks.json` |
| `vim/` | Vim and Neovim | syntax file, filetype detection, a small filetype plugin; Neovim connects to the language server with the configuration below |

Neither needs a build step. The test scripts in `vscode/test/` are optional.

## The language server

`lychee lsp` is a language server: it speaks the Language Server Protocol (3.17) on standard input and output. It is part of the compiler, so there is nothing else to install. Any editor with an LSP client can use it.

What it does:

- **Errors as you type.** Every change is checked with the compiler's own parser and type checker, and the errors appear in the editor with their `fix:` text. A syntax error does not stop the rest: the broken statement is skipped and the other statements and functions are still checked.
- **Quick fixes** for the fixes that are mechanical: a "did you mean" hint replaces the name, an unhandled error gets its `?`, a stray `?` is removed, `elif` becomes `else if`, a second `x := v` becomes `x = v`, a type like `number` becomes `int`, a lowercase struct name is capitalized, a `pub` is removed.
- **Hover**: the type of a variable or expression; the signature and the `//` comment above a function, struct or enum, including the standard library and the builtins; the functions of a module on an `import` line.
- **Go to definition** of locals, parameters, functions, structs, enums, variants, fields and constants, in the same file, in imported files and in the standard library (which is written to a temporary folder so the editor can open it).
- **Completion**: locals in scope, functions, struct fields and functions that take the value after `.`, variants after `EnumName.`, keywords, types, module names inside `import "`, and functions of standard modules not imported yet (accepting one adds the `import` line).
- **Signature help** inside a call, **document symbols** (the outline), **find references** and **rename**.

There is no formatting yet: the only formatter is written in Lychee (`compiler/fmt.lych`) and is not part of the compiler.

The server keeps unsaved text: if `a.lych` imports `b.lych` and both are open, an edit to `b.lych` rechecks `a.lych` at once. With `LYCHEE_TIME=1` in its environment the server writes how long each check took to standard error.

## Visual Studio Code

Copy `editors/vscode` to the VS Code extensions directory under the name `martindevbr.lychee-0.2.0` and restart VS Code:

- Windows: `%USERPROFILE%\.vscode\extensions\martindevbr.lychee-0.2.0`
- Linux and macOS: `~/.vscode/extensions/martindevbr.lychee-0.2.0`

Or build an installable file: in `editors/vscode` run `npx @vscode/vsce package`, then `code --install-extension lychee-0.2.0.vsix`.

The extension starts `lychee lsp` when a `.lych` file is opened. `lychee` must be on your `PATH`, or set its full path in the settings:

```json
{
	"lychee.path": "C:\\tools\\lychee.exe"
}
```

`lychee.server.enable: false` turns the server off and keeps only highlighting and snippets. After rebuilding the compiler, run **Lychee: Restart Language Server** from the command palette. Messages from the server go to the **Lychee** output panel.

The client is `vscode/extension.js`, about 300 lines of plain JavaScript with no npm packages. `vscode/test/client_test.js` runs it against the real server with a stand-in for the VS Code API.

Without the server, errors can still reach the Problems panel through a task: copy `vscode/examples/tasks.json` to `.vscode/tasks.json` in your project and run the `lychee check (current file)` task. Details are in [vscode/README.md](vscode/README.md).

## Vim and Neovim

The `vim/` directory has the standard runtime layout. Copy its contents, or the directory itself as a plugin, into your runtime path.

Vim, one of:

```
mkdir -p ~/.vim && cp -r editors/vim/* ~/.vim/
# or as a native package
mkdir -p ~/.vim/pack/lychee/start/lychee && cp -r editors/vim/* ~/.vim/pack/lychee/start/lychee/
```

Neovim:

```
mkdir -p ~/.local/share/nvim/site/pack/lychee/start/lychee
cp -r editors/vim/* ~/.local/share/nvim/site/pack/lychee/start/lychee/
```

On Windows use `%USERPROFILE%\vimfiles\` for Vim and `%LOCALAPPDATA%\nvim-data\site\pack\lychee\start\lychee` for Neovim.

With a plugin manager, point it at the `editors/vim` directory of this repository (or at a copy of it).

Files:

- `ftdetect/lychee.vim` sets the filetype to `lychee` for `*.lych`.
- `syntax/lychee.vim` does the highlighting, including `${ }` interpolation as code.
- `ftplugin/lychee.vim` sets `commentstring` to `//` and tabs for indentation.

### The language server in Neovim

Neovim 0.8 or newer has an LSP client built in. Add this to `init.lua` (the filetype comes from `ftdetect/lychee.vim` above):

```lua
vim.api.nvim_create_autocmd("FileType", {
  pattern = "lychee",
  callback = function(args)
    vim.lsp.start({
      name = "lychee",
      cmd = { "lychee", "lsp" },
      root_dir = vim.fs.dirname(vim.api.nvim_buf_get_name(args.buf)),
    })
  end,
})
```

`vim.lsp.start` reuses a running server for files with the same `root_dir`. Use the full path of the compiler in `cmd` if it is not on `PATH`. The usual LSP mappings then work: `K` for hover, `gd` (or `vim.lsp.buf.definition()`) for the definition, `vim.lsp.buf.references()`, `vim.lsp.buf.rename()`, `vim.lsp.buf.code_action()` for the quick fixes, and `<C-x><C-o>` for completion. On Neovim 0.11 the same table can go to `vim.lsp.config("lychee", { cmd = ..., filetypes = { "lychee" } })` followed by `vim.lsp.enable("lychee")`.

### Errors in Vim without a server

To see compiler errors in the quickfix list, add to your configuration:

```vim
autocmd FileType lychee setlocal makeprg=lychee\ check\ %
autocmd FileType lychee setlocal errorformat=%f:%l:%c\ %m
```

Then `:make` fills the quickfix list from the `file:line:col CODE message | fix: hint` lines. Vim users who want the language server can use an LSP plugin such as vim-lsp with the command `lychee lsp`.

## Other editors

Any editor with an LSP client can start `lychee lsp` for files ending in `.lych`. For example, Helix in `languages.toml`:

```toml
[language-server.lychee]
command = "lychee"
args = ["lsp"]

[[language]]
name = "lychee"
scope = "source.lychee"
file-types = ["lych"]
comment-token = "//"
language-servers = ["lychee"]
```

The TextMate grammar in `vscode/syntaxes/lychee.tmLanguage.json` can also be loaded by tools that read JSON TextMate grammars, for example the Shiki highlighter used by many documentation sites.

## Tests

From the repository root, after `cargo build --release`:

```
python tests/lsp/test_lsp.py              the server, driven over stdin and stdout with scripted requests
node editors/vscode/test/client_test.js   the VS Code client against the server
python editors/vscode/test/test_grammar.py
```

The first two run on CI. They need only Python 3 and Node.js, no editor and no packages.
