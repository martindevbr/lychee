# 16. Distribution

## 16.1 Package managers of the systems (P3, S)

**In short:** releases, install scripts and `lychee upgrade` exist. Packages for winget, Scoop, Homebrew and apt do not.

## 16.2 Antivirus and code signing on Windows (P2, S)

**In short:** Windows Defender sometimes removes fresh programs by guesswork, also ours, because they are unsigned and nobody has seen them.

**What is missing:** a version resource and a checksum in the file (it has a manifest), a code-signing certificate for the releases, which the owner has to buy, and reports of false positives to the vendors.
