# 16. Distribution

## 16.1 Package managers of the systems (P3, S)

**In short:** releases, install scripts and `lychee upgrade` exist. Packages for winget, Scoop, Homebrew and apt do not.

## 16.2 Antivirus and code signing on Windows (P2, S)

**In short:** executables written directly by a custom compiler are often flagged by antivirus programs and by SmartScreen, because they look unusual and are unsigned.

**Underneath:**
- Make the PE files look standard: correct checksum, a rich header is not needed, a version resource, a manifest.
- Sign the compiler releases with a code-signing certificate.
- Report false positives to the vendors. Test with Windows Defender in CI.

## 16.3 Smaller executables (P3, S)

**In short:** "hello world" is 5.5 KB, and a guestbook site is 27 KB. That is already small, but the runtime parts that a program does not use (threads, for example) are always included.

**Underneath:** a reachability pass over the whole program that drops unused runtime and library functions, including those reached only through the thread machinery.
