# std/chip

Only for programs built with `lychee build --target esp32c3` or `--target esp32s3`, microcontrollers; see [EMBEDDED.md](../EMBEDDED.md).

```
pin_out(pin int)                  makes a pin an output: 0 to 21, on the ESP32-S3 also 33 to 48
pin_in(pin int, up bool)          an input; with up, held high by the chip until something pulls it low
pin_set(pin int, on bool)         3.3 V or 0 V
pin_get(pin int) bool             the level at the pin, also of an output
rgb_led(pin int, red int, green int, blue int)
                                  the coloured light of many boards (WS2812), each colour 0 to 255
chip_board(name str)              the board, as in chip_board("cardputer"): its pins are checked too; no code
pin_allow(pin int)                two uses of a pin, or its USB port, on purpose; no code
time_us() int                     microseconds since the start of the chip
on_pin(pin int, edge str, f fn()) runs f at every edge, "rising", "falling" or "change", while the program waits
on_button(pin int, f fn())        makes the pin an input that is held high, and runs f each time it is pressed to ground
off_pin(pin int)                  the pin has no handlers any more
every(ms int, f fn()) int         runs f every ms milliseconds while the program waits; a number for stop_timer
after(ms int, f fn()) int         runs f once, in ms milliseconds
stop_timer(id int)                ends a timer of every or after
wait_events()                     waits for ever; returns when no handler is left
pins_lost() int                   edges that were lost because more than 32 came before the program waited
watchdog(ms int)                  the program starts anew when watchdog_feed() does not come for ms; 0 ends it
watchdog_feed()                   the program is well
deep_sleep(ms int)                nearly everything off; the program starts anew after it
deep_sleep_pin(pin int, high bool, ms int)
                                  ... until the pin is at 3.3 V (high) or 0 V, or after ms; 0 for no time
light_sleep(ms int)               the processor stops, and goes on where it was
woke_by() str                     why the program started: "timer", "pin", "watchdog" or "power"
chip_mhz(mhz int) int             the clock of the processor: 80, 160, on the ESP32-S3 also 240; what it is now
reg_read(addr int) int            a register of 32 bits, read once
reg_write(addr int, v int)        writes the low 32 bits of v, once
```

```
on_button(9, () => { pin_set(8, !pin_get(8)) })
every(1000, () => { println("${read_sensor()}") })
wait_events()
```

Handlers run one after the other in the one thread, and only where the program waits: in `sleep`, `read_line`, `recv`, `select` and `wait_events`. So they may use everything that the program uses, without locks, and `recv` waits for what a handler sends. The compiler warns of an endless loop that never waits. An interrupt writes down each edge with its time, at any moment; the last 32 are kept until the program waits. A handler that waits itself does not start others: a `recv` in it for what only another handler sends ends the program with "deadlock", which `attempt` does not catch; give it a time (`recv(c, 100)`). A button counts when it was still for 20 ms.

A device with a battery measures, sleeps and starts again; nothing in memory is left then:

```
fn main() {
	if woke_by() == "pin" { println("button") }
	watchdog(10000)
	println("${read_sensor()}")
	deep_sleep_pin(4, false, 60000)
}
```

Pins 0 to 21 of the ESP32-S3 and 0 to 5 of the ESP32-C3 can wake the chip (`E053` says so); the pin is held at the other level meanwhile. The USB port of the chip goes away in every sleep and comes back after it. `light_sleep` misses edges at pins and stops the watchdog; handlers of `every` and `after` that came due run after it. It keeps the oscillators on, so it takes more current than the least that the chip can do. `chip_mhz` changes neither times nor the serial port nor the buses. For 240 MHz it raises the voltage of the processor first; when the chip does not take that, the clock stays, and the number returned says so.

In the simulator, `LYCHEE_SIM="9=0@100 9=1@250" lychee run --target esp32s3 main.lych` presses a button at pin 9 from 100 to 250 ms. Watchdog, sleep and clocks work there too; time asleep is left out. On real boards these parts have not been tried yet: `tests/tools/board/devices.lych` is the program for that.

I2C and SPI for sensors and displays are in [std/bus](bus.md).

The light is often at pin 48 or 38 of an ESP32-S3 and at pin 8 of an ESP32-C3. The compiler follows constants through the program and refuses with `E053`: pins that the chip or the board lacks or needs (flash memory, USB), one pin for two purposes, `pin_set` without `pin_out`, bus speeds and addresses that cannot be, lists above the memory. Boards: `cardputer`, `cardputer-adv`, `esp32-c3-devkitm-1`, `esp32-s3-devkitc-1-n8`, `-n8r2`, `-n8r8`, `-n16r8` or `-n32r16v`, `xiao-esp32c3`, `xiao-esp32s3`, `xiao-esp32s3-sense`.
