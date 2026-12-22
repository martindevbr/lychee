# std/chip

Only for programs built with `lychee build --target esp32c3`, a microcontroller; see [EMBEDDED.md](../EMBEDDED.md#programs-for-the-esp32-c3).

```
pin_out(pin int)                  makes pin 0 to 21 an output
pin_in(pin int, up bool)          an input; with up, held high by the chip until something pulls it low
pin_set(pin int, on bool)         3.3 V or 0 V
pin_get(pin int) bool             the level at the pin, also of an output
reg_read(addr int) int            a register of 32 bits, read once
reg_write(addr int, v int)        writes the low 32 bits of v, once
```
