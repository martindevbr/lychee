# 20. Devices and radio

One set of libraries for sensors, displays, Bluetooth and Wi-Fi that serves microcontrollers, Linux boards and desktops, and of which a program carries only what it uses.

**Decided:** the first radio is a second chip behind a serial port, with open documentation. Closed code of a manufacturer is linked only with the owner's consent.

## 20.1 One description of a device for every system (P1, M)

**In short:** a driver is written once, against a bus and not against a chip. The same program runs on an ESP32, on a Raspberry Pi and, with a simulated device, on a desktop or in CI. Today there are pins and registers, so no sensor can be read without writing the bus by hand.

**Underneath:**
- `std/bus`: an I2C bus and an SPI bus as plain values, `i2c_read`, `i2c_write`, `spi_move`. Three layers below: registers on the ESP32-S3, `/dev/i2c-*` and `spidev` on Linux, and a list of expected traffic for tests.
- No interfaces in the language are needed: the bus is one struct, and the target decides what is under it.
- The errors that happen in practice, named: nobody answers at this address, the line is held low, no pull-up.
- Proof: two controllers of the same chip connected to each other, then one sensor and one display on a board.

Rust has this split and it works: drivers over [`embedded-hal`](https://docs.rs/embedded-hal-bus), the same drivers on [Linux](https://docs.rs/linux-embedded-hal), and [a mock for tests](https://docs.rs/crate/embedded-hal-mock/latest).

## 20.2 The compiler checks the hardware (P2, L)

**In short:** before anything is flashed, the build says which pins, how much memory and which abilities the program uses, and refuses what the board does not have. An agent can then wire and program a board without trying things on it.

**What exists** (searched on 22 December 2026). Every part of this exists somewhere:

| | Pins used twice | Pins the board needs itself | Memory | What the program can do |
|---|---|---|---|---|
| [ESPHome](https://esphome.io/guides/configuration-types/) | an error | an error for the flash pins, a warning for those read at reset | not found | the program is a configuration, not code |
| [Hubris](https://github.com/oxidecomputer/hubris/blob/master/app/demo-stm32f4-discovery/app.toml) | not found | no | flash, RAM and stack for each task in a file; [the build fails above them](https://github.com/oxidecomputer/hubris/blob/master/build/xtask/src/dist.rs) | each task lists its devices by hand, and the hardware enforces it |
| Rust with [esp-hal](https://docs.espressif.com/projects/rust/esp-hal/1.0.0-beta.0/esp32c6/src/esp_hal/peripheral.rs.html) or [Embassy](https://embassy.dev/book/) | an error: a pin is a value that can be given away once | no | the linker's limits for the whole image | no |
| [Zephyr](https://docs.zephyrproject.org/latest/develop/optimizations/tools.html) | [the documentation of its pins](https://docs.zephyrproject.org/latest/hardware/pinctrl/index.html) names no check | not found | reports by symbol and file | [Kconfig](https://docs.zephyrproject.org/latest/build/kconfig/setting.html): what a feature needs; a wish that cannot be met is a warning |
| [TinyGo](https://tinygo.org/docs/reference/usage/misc-options/) | not found | not found | a report by package, "estimates" | no |
| [Tock](https://book.tockos.org/doc/tock_binary_format) | not found | not found | not looked at | each app lists the drivers it may call |
| [GNATstack](https://docs.adacore.com/live/wave/gnatstack/html/gnatstack_ug/The_GNATstack_Tool.html), [cargo-call-stack](https://github.com/japaric/cargo-call-stack), [StackAnalyzer](https://absint.com/press/sa.htm) | | | the largest stack, from the graph of calls | |
| [Hume](https://www.academia.edu/2898121/The_EmBounded_Project) (research) | | | proven limits of time and memory, with certificates | |
| [Capslock](https://github.com/google/capslock) (Go, not for chips) | | | | what each package reaches, through all its calls |

Not the same thing, but looked at: [SPARK](https://blog.adacore.com/formal-proof-on-device-drivers-with-spark) proves that a driver is free of run-time errors, and [Clash](https://clash-lang.org/blog/0007-signals) refuses mixed clocks in the design of hardware.

**Is it new?** The ideas are not. What we did not find is one tool that does all four **from the ordinary code of the program**: ESPHome, Hubris and Tock check what somebody wrote in a file beside the code, and Rust checks pins but not the board, the cost or the abilities. The search was a day's reading of public pages, not a study. So the claim may be "we know of no other compiler that does these together", and never "the first".

**Why it is worth building here:** the compiler sees the whole program, already walks from function to function to find what a target lacks (`tg_missing`), has a frame size for each function in the table for traces, and writes the image itself. Little of it is new machinery.

**Steps, each useful alone:**
1. **The report (S).** `lychee build --target esp32s3` prints flash and RAM by module and by feature, the largest stack along the calls (or the recursion that prevents a number), and the abilities: "pins, I2C; no radio, no files".
2. **The board (M).** A board is a small file: its pins, which are taken and by what, its memory. `import "board/..."` or `--board`. A pin given as a constant is checked when compiling, one computed at run time when it is used. The error names a free pin that can do the same.
3. **The lock (M).** The abilities are kept in the project. When a change or a new package adds one, the build stops and names the chain of calls that leads there. This is item 19.8 for programs on servers too: build it once.
4. **The budget (S).** Limits for flash, RAM and stack in the same file. A build above them fails and lists what costs most.

**What would show that it is worth it:** ten mistakes that people make with boards (pin of the flash memory, pin used twice, input-only pin as output, stack too small, image too large and so on), and how many each tool finds before flashing. If ours does not find clearly more than ESPHome and Rust, it stays at steps 1 and 4.

**Left out:** the longest run time (WCET). It needs a model of the cache and the bus of each chip, and nobody asks for it here.

## 20.3 Record a device, replay it without one (P2, S)

**In short:** the traffic of a bus on real hardware is recorded once and becomes a test that runs anywhere. An agent without the board can then change a driver and see whether it still works. A recording is a text file, so it can be read and written by hand. It is one more layer under `std/bus`, and comes with it or right after.

## 20.4 Bluetooth Low Energy (P2, L)

**In short:** advertise, scan, connect, read and write values, with one API on every system.

**Underneath:** the interface between the radio and the software above it (HCI) is a public standard and runs over a serial port. The radio chip can be a board with [Zephyr's open controller](https://docs.zephyrproject.org/latest/samples/bluetooth/hci_uart/README.html), or [an ESP32 as a controller only](https://components.espressif.com/components/espressif/esp_hosted/versions/2.0.8/examples/host_nimble_bleprph_host_only_uart_hci). One host stack in Lychee serves a chip, Linux and Windows, all through that port, so the layer for the Bluetooth of Windows itself can wait. Pairing uses the ciphers of std/crypto. Classic Bluetooth (audio) is not planned.

**Needs:** serial ports (number 10 of [the libraries](../LIBRARIES.md)) and a radio board, which the owner has to have.

## 20.5 Wi-Fi and the network on chips (P3, L)

**In short:** `http_get` and TLS on a microcontroller, with the same code as on a server.

**Underneath:**
- **First:** a second chip with [ESP-AT](https://docs.espressif.com/projects/esp-at/en/latest/esp32c3/AT_Command_Set/index.html), whose commands are documented. It does Wi-Fi and TCP itself, so `std/net` on the chip is a small layer that speaks to it. TLS stays in Lychee; its memory use has to come down.
- **Later, if somebody needs it:** a TCP/IP stack in Lychee over plain frames, testable on Linux without hardware.
- Be honest in the documentation: the second chip runs the closed radio code of its maker. What stays open is every byte of our program.
- Only networks and devices of the user: no monitor mode, no injection of frames.

## 20.6 Only what is used (P2, S)

**In short:** a program that blinks a light carries no radio, no TCP and no floats. Functions that nothing reaches are left out already. Missing is a size for each example in `examples/chip`, kept in a file and compared in CI, so that none grows unnoticed. It is the first use of the report of 20.2.

## 20.7 Faster on the ESP32-S3 (P3, M)

240 MHz (a direct switch stopped the chip), the second core, the 8 MB of extra memory, work on bits (CRC takes 1.8 times the cycles of C), and floats: the chip computes single precision only, and Lychee has only doubles.
