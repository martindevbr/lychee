# Installing Lychee

To try the language without installing anything, use the [playground](https://martindevbr.github.io/lychee/play/): it runs the real compiler in the browser, which turns the program into WebAssembly ([PLAYGROUND.md](PLAYGROUND.md) says what it can and cannot do).

## Installing a release

Windows (PowerShell, no administrator rights; installs to `%LOCALAPPDATA%\Programs\lychee` and adds it to your user `PATH`):

```
irm https://raw.githubusercontent.com/martindevbr/lychee/main/install.ps1 | iex
```

Linux (installs to `~/.local/bin`):

```
curl -fsSL https://raw.githubusercontent.com/martindevbr/lychee/main/install.sh | sh
```

Both download the latest [release](https://github.com/martindevbr/lychee/releases) and check its SHA-256 sum before installing. Later, `lychee upgrade` does the same in place, and `lychee version` prints the version you have. Releases exist for Windows on x86-64 and for Linux on x86-64 and [ARM64](ARM64.md), and for [macOS](MACOS.md) on Apple silicon; to build from source, see [Building from source](#building-from-source).

Then start a project:

```
lychee new site mysite      or api, cli, worker
cd mysite
lychee test main.lych
lychee run main.lych
```

## Building from source

You need Windows 10 or 11, or Linux, on x86-64. The compilers for ARM64 and macOS are made there too: `lychee build --target linux-arm64 compiler/lyc.lych`, or `macos-arm64`. The compiler is written in Lychee, so a compiler builds it: a released `lychee` on your `PATH`, or the one named with `--seed`. When it is too old for this tree, `--download` takes the release pinned in `tools/seed.json` and checks its SHA-256.

```
git clone https://github.com/martindevbr/lychee
cd lychee
lychee run tools/build.lych
```

The script builds the compiler again with the result until two builds in a row are the same file, so nothing of the first one is left in it. The result is a single file, `target/release/lychee.exe` (`lychee` on Linux). Copy it anywhere on your `PATH`.

## Commands

```
lychee run examples/hello.lych      compile and run
lychee test tests/core.lych         run the test blocks of a file
lychee build examples/site.lych     write examples/site.exe
lychee check file.lych              report errors only
lychee profile file.lych            which lines take the time (Windows, macOS, Linux on x86-64, and `--target wasm` in node)
lychee run --record bug.rec file.lych   write down a run; `lychee replay bug.rec` repeats it (docs/RECORDING.md)
lychee summary file.lych            public signatures without bodies (also a package or std module)
lychee add github.com/u/repo@v1.0  download a package and pin it in lychee.mod and lychee.lock
lychee get                         download the packages lychee.lock pins; builds never use the network
lychee fmt                         put the files of a directory in the canonical layout
lychee context NAME                what a change of a function or type needs to know
lychee edit                        change definitions by name (lychee spec edit)
lychee doc sort_by csv redirect    how to use functions, modules and what fits a word, in one answer
lychee spec                        print the language specification
lychee spec http csv               how to use modules
lychee mcp                         the compiler as tools for a coding agent
lychee lsp                         language server for editors
lychee new api myapi               start a project: app, site, api, cli or worker
lychee upgrade                     replace lychee with the latest release
```

`--target` right after the command chooses another system: `windows`, `linux`, `linux-arm64`, `macos-arm64`, `wasm`, `esp32c3` or `esp32s3`. Add `--json` there to get diagnostics as JSON lines. Where the fix is mechanical, each line also carries the edit to apply; the format is in [REFERENCE.md](REFERENCE.md#json-diagnostics).

## Editors

`lychee lsp` is a language server built into the compiler. In an editor it shows errors as you type, with their fix, and gives hover with types and doc comments, go to definition (into imported files and the standard library too), completion, signature help, an outline, find references, rename and quick fixes. [editors/](../editors) has a VS Code extension that starts it, the Neovim configuration, and highlighting for both. Setup is in [editors/README.md](../editors/README.md).
