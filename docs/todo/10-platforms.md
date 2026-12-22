# 10. Platforms

**Goal:** one language for every place code runs: microcontrollers, phones, browsers, desktops and servers. The same source should build for each target, and the compiler should say exactly which features a target lacks.

Today Lychee runs on x86-64 Windows and x86-64 Linux only.

## 10.1 More instruction sets (P1, L)

**In short:** a new system is a small piece of work now: `compiler/target.lych` describes each, the compiler says what a target lacks, and [BACKEND.md](../BACKEND.md) says what a new one must supply. Instruction sets beyond x86-64, WebAssembly and RISC-V of 32 bits are missing, and so are targets named by triples.

**Underneath:** split the work into three layers.

- **Backends by instruction set**, below the IR. Each is an instruction selector, a register description and an encoder: x86-64 (done), ARM64, ARM Thumb-2, RISC-V (RV32 and RV64), Xtensa, WebAssembly, and later AVR.
- **Object formats**: PE (done), ELF (done, static only), Mach-O, Wasm modules, raw binary and Intel HEX for chips.
- **Runtime layers by system**, in Lychee, like `std/os_windows.lych` and `std/os_linux.lych` today. Each layer defines the same `__os_*` functions: Windows, Linux, macOS, the BSDs, Android, iOS, WASI, the browser, FreeRTOS/ESP-IDF, and bare metal with no system at all.

Then a target is a triple such as `riscv32-esp32c3-baremetal` or `arm64-macos`, chosen with `--target`.

**Also needed:**
- **Capability checks.** A target declares what it has: files, threads, network, floats in hardware, heap size. Using `std/fs` on a chip without files must be a compile error with a clear `fix:`, not a crash.
- **A portable intermediate.** Every backend shares the same optimizations, so speed work in section 2 helps every target at once.
- **Testing every target in CI with emulators:** QEMU for ARM, RISC-V and Xtensa, Wasmtime for WASI, and a headless browser.

## 10.2 Microcontrollers (P1, L)

**Progress** (after 0.13): works in a simulator for the ESP32-C3: RV32IMC generator, system layer, `std/chip`, simulator in Lychee. Missing: a test on a real chip, clock, interrupts, sleep, device libraries, radio, smaller list elements, and Xtensa for the ESP32-S3.

**In short:** run Lychee firmware on chips with a few hundred kilobytes of RAM or less. That covers the ESP32 family, STM32 and other Cortex-M boards, Raspberry Pi Pico (RP2040 and RP2350), nRF52 and nRF53, and even 8-bit AVR (Arduino Uno). The ESP32 work is paused at a bytecode virtual machine prototype.

**Underneath:**
- **Two delivery forms.**
  - Native code per chip, the fastest form.
  - A compact bytecode with a tiny interpreter, for chips without a backend yet and for updating programs without reflashing.
- **Instruction sets:** RISC-V RV32IMC (ESP32-C3/C6/H2, GD32V, CH32V), Xtensa LX6/LX7 (ESP32, ESP32-S3), ARM Thumb-2 (Cortex-M0+/M3/M4/M7/M33), and AVR as a stretch.
- **Memory with no operating system:**
  - a fixed heap given at link time, with reference counting kept, because it is deterministic, which suits firmware;
  - stack and heap limits checked at compile time where possible;
  - no allocation in interrupt handlers.
- **Hardware access:**
  - volatile register reads and writes (item 13.3);
  - interrupts declared as functions;
  - a small portable layer for GPIO, timers, I2C, SPI, UART, ADC and PWM, so the same program runs on different boards;
  - board files that describe pins and peripherals.
- **Vendor SDKs:** on ESP32, link with ESP-IDF to get Wi-Fi, Bluetooth and FreeRTOS tasks. Elsewhere, run bare metal or on Zephyr or FreeRTOS. Threads (section 5) map to RTOS tasks.
- **Tooling:** `lychee flash` and `lychee monitor` for each board family, and a size report that shows flash and RAM used by each function.
- **Low memory:** dead code removal (item 16.3), no runtime parts a program does not use, and integer types of exact width (item 6.3).

The plan and its open questions are in `docs/EMBEDDED.md`.

## 10.3 Web browsers: threads and a UI library (P1, M)

**Now** (after 0.14): threads are done, with workers and messages and no shared memory. Open: tests in Firefox and Safari, cheaper messages between workers (shared memory where a page has the headers), files shared between workers, and a small UI library.

**In short:** Lychee programs run in the browser through WebAssembly and `std/js` ([WASM.md](../WASM.md)).

**What is missing:**
- threads mapped to Web Workers, where the browser allows it;
- a small UI library for building pages: components, state and events, designed by the same token measurements as the rest of the language;
- tests in Firefox and Safari.

## 10.4 Servers and desktops (P2, L)

**In short:** cover every common server and desktop system.

**Underneath:**
- **ARM64 on Linux and Windows:** cloud servers such as AWS Graviton, and Windows on ARM laptops.
- **macOS on Intel and Apple Silicon:** a Mach-O writer, calls through `libSystem` (macOS has no stable system call interface), and ad-hoc code signing, which Apple Silicon requires.
- **FreeBSD, OpenBSD and NetBSD:** small layers, since they are close to Linux.
- **Containers:** a static Linux binary already runs in an empty container image. Document it and give a template.
- **WASI:** WebAssembly outside the browser, for serverless platforms and sandboxes (Cloudflare Workers, Fastly, Wasmtime).

## 10.5 Phones (P3, L)

**In short:** Android and iOS apps.

**Underneath:**
- **Android:** ARM64 Linux with the Android system library (Bionic). An app needs a Java or Kotlin shell, so Lychee would produce a native library (item 13.2) called through JNI.
- **iOS:** ARM64 Mach-O, a static library linked into an Xcode project, and Apple signing.
- In both, the UI either stays native or uses a web view with the browser target (item 10.3).

## 10.6 GPUs and accelerators (P3, L)

**In short:** run number-heavy code on graphics cards.

**Underneath:** compile a restricted subset of Lychee (no allocation, no strings) to SPIR-V for Vulkan or to WGSL for WebGPU, the same way other languages offer GPU kernels. This is far from the current goals and is listed so it is not forgotten.
