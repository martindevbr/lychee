# Editor support for Lychee

| Directory | Editor | What it has |
|---|---|---|
| `vscode/` | Visual Studio Code | TextMate grammar, language configuration, snippets, a `$lychee` problem matcher for `lychee check`, a sample `tasks.json` |
| `vim/` | Vim and Neovim | syntax file, filetype detection, a small filetype plugin |

Neither needs a build step. The test scripts in `vscode/test/` are optional.

## Visual Studio Code

Copy `editors/vscode` to the VS Code extensions directory under the name `martindevbr.lychee-0.1.0` and restart VS Code:

- Windows: `%USERPROFILE%\.vscode\extensions\martindevbr.lychee-0.1.0`
- Linux and macOS: `~/.vscode/extensions/martindevbr.lychee-0.1.0`

Or build an installable file: in `editors/vscode` run `npx @vscode/vsce package`, then `code --install-extension lychee-0.1.0.vsix`.

To see compiler errors in the Problems panel, copy `vscode/examples/tasks.json` to `.vscode/tasks.json` in your project and run the `lychee check (current file)` task. Details are in [vscode/README.md](vscode/README.md).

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

To see compiler errors in the quickfix list, add to your configuration:

```vim
autocmd FileType lychee setlocal makeprg=lychee\ check\ %
autocmd FileType lychee setlocal errorformat=%f:%l:%c\ %m
```

Then `:make` fills the quickfix list from the `file:line:col CODE message | fix: hint` lines.

## Other editors

The TextMate grammar in `vscode/syntaxes/lychee.tmLanguage.json` can also be loaded by tools that read JSON TextMate grammars, for example the Shiki highlighter used by many documentation sites.
