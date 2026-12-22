# 10. Platforms

**Goal:** one language for every place code runs: microcontrollers, phones, browsers, desktops and servers. The same source builds for each target, and the compiler says which features a target lacks.

Today: Windows and Linux on x86-64, WebAssembly, and the ESP32-C3 in a simulator. In branches not merged when this was written: Linux on ARM64 (`agente-wasm`), tested in a simulator, and the ESP32-S3 (`agente-esp32s3`), tested on a board.

## 10.1 ARM64 on real processors (P2, S)

**In short:** what the branch leaves open: a run on hardware (a CI machine with ARM64 is enough to start), pages of 16 and 64 KB, the checking mode of the interpreter, and speed: the atomic instructions of ARMv8.1, AES, SHA-256 and NEON for std/crypto and std/linalg. A server on ARM64 without the AES instructions is slow at https.

Other instruction sets (RISC-V of 64 bits, ARM Thumb-2 for the many Cortex-M boards) come when somebody has the hardware and a use for them. Thumb-2 is the most useful of them.

## 10.2 Microcontrollers: clock, interrupts, sleep (P2, L)

**In short:** programs run on the ESP32-S3 without an operating system. Missing beside the devices of chapter 20: interrupts declared as functions, sleep modes, a first test of the ESP32-C3 on a board, and `lychee flash` and `lychee monitor`, which need serial ports on Windows and Linux ([LIBRARIES.md](../LIBRARIES.md), number 10). The design is in [EMBEDDED.md](../EMBEDDED.md).

## 10.3 Web browsers: a UI library (P2, L)

**In short:** programs run in the browser through WebAssembly and `std/js` ([WASM.md](../WASM.md)), threads included. A page still needs JavaScript or `std/js` by hand for each element: `std/ui`, number 6 of [the libraries](../LIBRARIES.md). Also open: tests in Firefox and Safari.

## 10.4 macOS, and WebAssembly outside the browser (P2, L)

**In short:** what many developers sit in front of, and cannot use.

**Underneath:**
- **macOS on Apple Silicon:** the ARM64 generator, a Mach-O writer, calls through `libSystem` (macOS has no stable system call interface), and ad-hoc code signing. It needs a machine to test on; whether one of CI is enough has to be tried.
- **WASI:** the modules already use the calls of WASI preview 1, but come with a JavaScript loader. Say what runs under Wasmtime and test it.
- **Windows on ARM64** comes after macOS: it runs the x86-64 programs.

## 10.5 Phones (P3, L)

**In short:** Android and iOS apps. A site or a WebAssembly page works on phones today. A native app needs a library that a Java, Kotlin or Swift shell calls (item 13.2). In doubt whether it is worth it beside the web page.
