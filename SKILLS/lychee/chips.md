# Microcontrollers and WebAssembly

## ESP32-S3 and ESP32-C3

One program without an operating system. The S3 was tried on real boards, the C3 only in the simulator: say so. There is no radio, and no threads, files, network, interrupts or sleep modes; the compiler refuses them. Text, lists, maps, JSON and math work.

```chip
import "std/chip"

const LED = 8
const BUTTON = 9

fn main() {
	pin_out(LED)
	pin_in(BUTTON, true)                              // held high until it is pressed
	on := false
	for i in 0..4 {                                   // on a device: while true
		if !pin_get(BUTTON) { println("pressed") }
		on = !on
		pin_set(LED, on)
		sleep(50)
	}
	println("done")
}
```

- Which pin has what is in the papers of the board: ask, do not guess. `rgb_led(48, 0, 20, 0)` is the coloured light of many boards with an S3 (pin 48 or 38; 8 with a C3).
- `println` and `read_line` are the serial port.
- Without a board: `lychee run --target esp32s3 main.lych` and `lychee test --target esp32s3 main.lych` use a simulator. `LYCHEE_SIM=pins` prints each change of a pin.
- Onto a board: `lychee flash --target esp32s3 main.lych --monitor --for 10` finds the port, writes, checks, starts the program and shows 10 seconds of its output. It replaces what was on the chip, so ask the user first; a program that lychee did not make stays until you add `--replace`, and `lychee flash --save old.bin` keeps a copy. No answer: hold the button BOOT while plugging the board in.
- `lychee monitor` shows the output again later. A program that ends gives its exit code to the command.
- All of std/chip: `lychee spec chip`. Sensors and displays over I2C and SPI, on the S3: `lychee spec bus`.
- Make lists once, before the loop: `make([]float, 8, 0.0)` and an index that goes round. On the C3 a float operation takes hundreds of instructions: count in ints.

## WebAssembly

`lychee build --target wasm main.lych` writes a module for pages and node, `lychee run --target wasm main.lych` runs it in node. In a page std/js calls JavaScript: `lychee summary std/js`.
