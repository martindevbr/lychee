# std/chip

Only for programs built with `lychee build --target esp32c3` or `--target esp32s3`, microcontrollers; see [EMBEDDED.md](../EMBEDDED.md).

```
pin_out(pin int)                  makes a pin an output: 0 to 21, on the ESP32-S3 also 33 to 48
pin_in(pin int, up bool)          an input; with up, held high by the chip until something pulls it low
pin_set(pin int, on bool)         3.3 V or 0 V
pin_get(pin int) bool             the level at the pin, also of an output
rgb_led(pin int, red int, green int, blue int)
                                  the coloured light of many boards (WS2812), each colour 0 to 255
time_us() int                     microseconds since the start of the chip
reg_read(addr int) int            a register of 32 bits, read once
reg_write(addr int, v int)        writes the low 32 bits of v, once
```

## I2C

Sensors, keyboards and small displays, on any two pins. The chip leads; a device answers at its address, 0 to 127.

```
b := i2c_open(8, 9, 400000)?            data pin, clock pin, clocks a second (up to 400000)
i2c_scan(b)?                            the addresses that answer; it only reads
i2c_write(b, 0x34, [byte(1), byte(5)])? here register 1 becomes 5
i2c_read(b, 0x34, 2)?                   []byte
i2c_ask(b, 0x34, [byte(1)], 2)?         sends, then reads at once: two registers from 1 on
```

The errors say what is wrong with the wires: nobody answers at the address, a wire is held low, another master uses the bus. A device that was cut off in the middle of a byte is freed when the bus is opened. The pulls to 3.3 V inside the chip are weak: a longer cable needs resistors.

## SPI

Displays and memories, on any pins, by the controller of the chip. There is one bus.

```
s := spi_open(36, 35, -1, 37, 40000000)?   clock, out, in, select, clocks a second (up to 80 million);
                                           in and select may be -1
spi_send(s, data)                          select is low from the first byte to the last
spi_move(s, data)?                         sends, and gives as many bytes that came meanwhile
```

Data stands when the clock rises (mode 0). [examples/chip/cardputer](../../examples/chip/cardputer) drives a screen and a keyboard with the two.

The light is often at pin 48 or 38 of an ESP32-S3 and at pin 8 of an ESP32-C3. The pins that have another job on a board are for its papers to say.
