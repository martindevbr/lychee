# 20. Devices and radio

One set of libraries for sensors, displays, Bluetooth and Wi-Fi that serves microcontrollers, Linux boards and desktops, and of which a program carries only what it uses.

## 20.1 One description of a device for every system (P1, L)

**In short:** a driver is written once, against a bus and not against a chip. The same program runs on an ESP32, on a Raspberry Pi and, with a simulated device, on a desktop or in CI.

**Underneath:**
- Small interfaces: `Pin`, `I2c`, `Spi`, `Uart`, `Radio`, `Net`. Each target has its layer: registers on a chip, `/dev/i2c-*` and `spidev` on Linux.
- I2C and SPI on the ESP32-S3 come first, then one sensor and one display as proof on a real board.
- Embedded Rust (`embedded-hal`), Zephyr and TinyGo have parts of this. Read them first, and take what works.

## 20.2 The compiler checks the hardware (P1, L)

**In short:** the idea that may be new as a whole. The compiler already follows which functions a program reaches; it can do the same with hardware. Before anything is flashed it would say:
- that two drivers want the same pin, or that a pin is used by the flash memory of this board;
- what each feature costs in flash and RAM, and an error when the sum does not fit;
- what the program can do at all: "uses Bluetooth, no Wi-Fi, no files", printed by the build and fixed in the project, so that a new dependency cannot quietly add a radio.

**Underneath:** a board is a small file (pins, memory, what is taken). Each error names the change to make, so that an agent can wire and program a board without trying things on it. Pins known only when the program runs are checked then.

**To prove before claiming it:** whether other tools do all of this together. Nobody has looked yet.

## 20.3 Record a device, replay it without one (P2, M)

**In short:** the traffic of a bus or a radio on real hardware is recorded once and becomes a test that runs anywhere. An agent without the board can then change a driver and see whether it still works.

## 20.4 Bluetooth Low Energy (P2, L)

**In short:** advertise, scan, connect, read and write values, with one API on every system.

**Underneath:** the interface between the radio and the software above it (HCI) is a public standard. One host stack in Lychee over HCI could serve a chip, a USB adapter and Linux. Windows does not give programs that access and needs a layer on its own API. Pairing uses the ciphers of std/crypto. Classic Bluetooth (audio) is not planned.

## 20.5 Wi-Fi and the network on chips (P2, L)

**In short:** `http_get`, `http_serve` and TLS on a microcontroller, with the same code as on a server.

**Underneath:**
- A small TCP/IP stack in Lychee over plain frames, which any radio or Ethernet chip can carry; it can be tested on Linux without hardware. TLS 1.3 exists, its memory use has to come down.
- The radio itself: Espressif gives the lowest layer only as closed libraries. **To decide by the owner:** link them for the targets that need them, which ends "the compiler writes every byte" there and needs a check of their license, or drive a second chip that has the radio, over a serial port. The second way is open, works with any main chip, and can come first.
- Only networks and devices of the user: no monitor mode, no injection of frames.

## 20.6 Only what is used (P1, M)

**In short:** a program that blinks a light carries no radio, no TCP and no floats. Functions that nothing reaches are left out already; tables, buffers and start-up work of a module have to follow the same rule.

**Goal, to be measured in CI:** a size for each example (light, sensor, Bluetooth, Wi-Fi), which may not grow unnoticed.

## 20.7 Faster on the ESP32-S3 (P2, M)

240 MHz (a direct switch stopped the chip), the second core, the 8 MB of extra memory, work on bits (CRC takes 1.8 times the cycles of C), and floats: the chip computes single precision only, and Lychee has only doubles.
