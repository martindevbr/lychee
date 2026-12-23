# Getting the compiler

`lychee version` prints the version when it is installed. If the command is missing, ask the user before you install it:

- Linux, x86-64 or ARM64, to `~/.local/bin`: `curl -fsSL https://raw.githubusercontent.com/martindevbr/lychee/main/install.sh | sh`
- Windows x86-64, in PowerShell: `irm https://raw.githubusercontent.com/martindevbr/lychee/main/install.ps1 | iex`

Open a new shell if the command is still not found. `lychee upgrade` installs the latest release. There are no releases for macOS or for Windows on ARM.

If it cannot be installed, read https://raw.githubusercontent.com/martindevbr/lychee/main/SPEC.md, which is the text of `lychee spec`, and say that the program was not compiled.
