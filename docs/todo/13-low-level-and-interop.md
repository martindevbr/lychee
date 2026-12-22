# 13. Low level and interop

## 13.1 Calling C libraries on Linux (P2, L)

**In short:** on Windows a program can call any DLL with `extern`. On Linux it cannot call C libraries at all, because executables are static and do not load shared libraries.

**Underneath:** a dynamic ELF that loads `libc.so` and others through the system loader, with the System V calling convention for `extern` functions. It must stay optional, so simple programs keep their static form without dependencies. It opens what will never be written here: GPU drivers, video, the clients of vendors.

## 13.2 Producing libraries (P3, M)

**In short:** Lychee can only produce programs. DLL and `.so` files with exported functions would let Python, Node or C call Lychee code, and are the first step to phones (item 10.5).

## 13.3 Raw memory for systems code (P3, M)

**In short:** pointer access exists only inside the standard library. On chips `reg_read` and `reg_write` cover the registers. An `unsafe` block, which tools can list, would open the rest to user programs. In doubt: every use of it takes away from the promise of safety, and nothing has asked for it yet.
