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
reg_read(addr int) int            a register of 32 bits, read once
reg_write(addr int, v int)        writes the low 32 bits of v, once
```

I2C and SPI for sensors and displays are in [std/bus](bus.md).

The light is often at pin 48 or 38 of an ESP32-S3 and at pin 8 of an ESP32-C3. The compiler follows constants through the program and refuses with `E053`: pins that the chip or the board lacks or needs (flash memory, USB), one pin for two purposes, `pin_set` without `pin_out`, bus speeds and addresses that cannot be, lists above the memory. Boards: `cardputer`, `cardputer-adv`, `esp32-c3-devkitm-1`, `esp32-c3-supermini`, `esp32-s3-devkitc-1-n8`, `-n8r8` or `-n16r8`, `xiao-esp32c3`, `xiao-esp32s3`, `xiao-esp32s3-sense`.
