# 10. Platforms

**Goal:** one language for every place code runs: microcontrollers, phones, browsers, desktops and servers. The same source builds for each target, and the compiler says which features a target lacks.

Today: Windows on x86-64, Linux on x86-64 and ARM64, WebAssembly, the ESP32-S3, tested on two boards, and the ESP32-C3 in a simulator.

## 10.1 ARM64: what is left (P2, S)

**In short:** the suites pass on an ARM64 server of GitHub in CI, and releases have `lychee` for it. Missing: a run on a Raspberry Pi and with pages of 16 and 64 KB, the time that programs take, `lychee profile`, the checking mode of the interpreter, and speed: the atomic instructions of ARMv8.1, vectors for std/linalg and std/fourier, SHA-512. The list is in [ARM64.md](../ARM64.md#what-is-missing).

Other instruction sets (RISC-V of 64 bits, ARM Thumb-2 for the many Cortex-M boards) come when somebody has the hardware and a use for them. Thumb-2 is the most useful of them.

## 10.2 Microcontrollers: clock, interrupts, sleep (P2, L)

**In short:** programs run on the ESP32-S3 without an operating system. Handlers of pins and times, sleep, the watchdog, 240 MHz, `lychee flash` and `lychee monitor` are written and have only met a simulator: `tests/tools/board/devices.lych` asks a real board. Missing beside the devices of chapter 20: a first test of the ESP32-C3 on a board, and both cores of the ESP32-S3. The design is in [EMBEDDED.md](../EMBEDDED.md).

## 10.3 Web browsers: a UI library (P2, L)

**In short:** programs run in the browser through WebAssembly and `std/js` ([WASM.md](../WASM.md)), threads included. Interactive pages: [std/ui](../modules/ui.md). Open there: an html(...) with only shapes of an `<svg>`, HTML from `raw_html` that a browser rearranges, less code for reading JSON, and tests in Firefox and Safari.

**Single screens of a JavaScript application are not converted.** Two were tried in BlueScreen (the vault, the plugin store): words, markup and pictures cost the same in both languages, and most of a screen is those.
Lychee gains where page and server share their types.

## 10.4 macOS, and WebAssembly outside the browser (P2, L)

**In short:** what many developers sit in front of, and cannot use.

**Underneath:**
- **macOS on Apple Silicon** is there ([MACOS.md](../MACOS.md)). What is missing: a program begun with `start` goes on when its parent was killed with -9, where Linux ends it with the parent (PR_SET_PDEATHSIG): macOS has nothing like it, so a small process between the two would have to watch the parent (kqueue, NOTE_EXIT). It would cost every `start` a process.
- **macOS, `--record`:** `lychee replay` knows the system calls of Linux only; it has to know those of libSystem (docs/RECORDING.md).
- **macOS, I2C and SPI** (std/bus): macOS has no devices for them; an adapter on USB would need its own code.
- **WASI:** the modules already use the calls of WASI preview 1, but come with a JavaScript loader. Say what runs under Wasmtime and test it.
- **Windows on ARM64** comes after macOS: it runs the x86-64 programs.

## 10.5 Phones (P3, L)

**In short:** programs with `std/ui` are signed apps for [Android](../ANDROID.md) and [iOS](../IOS.md). Missing: a run on real phones, for both; on iOS `std/peer`, what others share, work in the background, and what the App Store asks; on both, links by https that open the app, and messages pushed by a server.
