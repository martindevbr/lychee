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
reg_read(addr int) int            a register of 32 bits, read once
reg_write(addr int, v int)        writes the low 32 bits of v, once
```

```
on_button(9, () => { pin_set(8, !pin_get(8)) })
every(1000, () => { println("${read_sensor()}") })
wait_events()
```

Handlers run one after the other in the one thread, and only where the program waits: in `sleep`, `read_line`, `recv`, `select` and `wait_events`. So they may use everything that the program uses, without locks, and `recv` waits for what a handler sends. The compiler warns of an endless loop that never waits. An interrupt writes down each edge with its time, at any moment; the last 32 are kept until the program waits. A handler that waits itself does not start others: a `recv` in it for what only another handler sends ends the program with "deadlock", which `attempt` does not catch; give it a time (`recv(c, 100)`). A button counts when it was still for 20 ms.

In the simulator, `LYCHEE_SIM="9=0@100 9=1@250" lychee run --target esp32s3 main.lych` presses a button at pin 9 from 100 to 250 ms.

I2C and SPI for sensors and displays are in [std/bus](bus.md).

The light is often at pin 48 or 38 of an ESP32-S3 and at pin 8 of an ESP32-C3. The compiler follows constants through the program and refuses with `E053`: pins that the chip or the board lacks or needs (flash memory, USB), one pin for two purposes, `pin_set` without `pin_out`, bus speeds and addresses that cannot be, lists above the memory. Boards: `cardputer`, `cardputer-adv`, `esp32-c3-devkitm-1`, `esp32-s3-devkitc-1-n8`, `-n8r2`, `-n8r8`, `-n16r8` or `-n32r16v`, `xiao-esp32c3`, `xiao-esp32s3`, `xiao-esp32s3-sense`.
