# Getting the compiler

`lychee version` prints the version when it is installed. If the command is missing, ask the user before you install it:

- Linux, x86-64 or ARM64, to `~/.local/bin`: `curl -fsSL https://raw.githubusercontent.com/martindevbr/lychee/main/install.sh | sh`
- Windows x86-64, in PowerShell: `irm https://raw.githubusercontent.com/martindevbr/lychee/main/install.ps1 | iex`

Open a new shell if the command is still not found. `lychee upgrade` installs the latest release. There are no releases for macOS or for Windows on ARM.

Without a compiler, read https://raw.githubusercontent.com/martindevbr/lychee/main/SPEC.md, which is the text of `lychee spec`, and say that the program was not compiled.

## In a project

- `lychee new cli mytool` starts a project with a working program and tests; also `api`, `site` and `worker`. It costs reading its `main.lych`, so for a small program write your own file.
- Read `lychee summary file.lych` (signatures only) before you open a long file.
- `lychee.mod` and `lychee.lock` pin packages: `lychee get` downloads them, `lychee add github.com/user/repo@v1.2.0` adds one. Do not edit the lock.
- `lychee check --json file.lych` gives one JSON object per error; where the fix is mechanical, `edits` has the exact replacement. Apply the edits of a file from the last to the first.
- `lychee mcp` is an MCP server on standard input and output with the tools `spec`, `summary`, `check`, `test` and `run`. It helps an agent that has no shell; with a shell, the commands are enough.
