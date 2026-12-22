# std/bus

I2C and SPI for sensors, keyboards and displays. A driver takes the bus and does not know what is under it: the pins of a microcontroller, a device of Linux, or a recording on any computer.

```
import "std/bus"
b := i2c_open(8, 9, 400000)?            a chip: data pin, clock pin, clocks a second (up to 400000)
b := i2c_open_dev("/dev/i2c-1")?        Linux
i2c_scan(b)?                            the addresses that answer, 8 to 119; it only reads
i2c_write(b, 0x34, [byte(1), byte(5)])? here register 1 becomes 5
i2c_read(b, 0x34, 2)?                   []byte
i2c_ask(b, 0x34, [byte(1)], 2)?         sends, then reads at once: two bytes from register 1 on

s := spi_open(36, 35, -1, 37, 40000000)?   a chip: clock, out, in, select (in and select may be -1),
                                           clocks a second, up to 80 million
s := spi_open_dev("/dev/spidev0.0", 1000000)?   Linux
spi_send(s, data)?                      select is low from the first byte to the last
spi_move(s, data)?                      sends, and gives as many bytes that came meanwhile

p := bus_pin(34)?                       an output that a device has beside its bus (chips only)
bus_pin_set(p, true)?
```

The errors say what is wrong with the wires: nobody answers at the address, a wire is held low, another master uses the bus, no right to use the device of Linux. SPI is mode 0: data stands when the clock rises. On a chip there is one SPI bus, and the pulls to 3.3 V for I2C are weak: a longer cable needs resistors. Linux sends more than 4096 bytes over SPI in parts and lets the select line go between them.

## Recordings

A tape keeps what goes over the buses as text, and the text takes the place of the devices later: a driver can be changed and tested without the board.

```
t := tape_new()                         keeps
i2c_record(b, t)  spi_record(s, t)  bus_pin_record(p, t)
tape_text(t)

t := tape_read(text)?                 answers
b := i2c_replay(t)  s := spi_replay(t)  p := bus_pin_replay(t, 34)
tape_end(t)?                           fails when the recording has more than the program asked for
tape_bytes(data)                         bytes as a tape writes them: " D0 60"
```

```
# a remark
i2c 0x69 send 00 get 24                 two hexadecimal digits a byte
i2c 0x69 send 7D 0E
i2c 0x50 get fails I2C: nobody answers at address 0x50
pin 34 low
spi send 2A 00*3 (F8 00)*120            a byte or a pair many times
spi send 9F 00 get 00 EF
```

A program that asks for something else than the recording has fails with both lines. All buses and pins of one tape share one order.

## Drivers

**std/bmi270**, a motion sensor on I2C: `m := bmi270_open(b, 0x69)?`, `bmi270_celsius(m)?`, `bmi270_ticks(m)?` (its clock, 39.0625 microseconds a step). It measures motion only with a program of about 8 KB that its maker, Bosch, publishes under a license of its own and that Lychee does not carry: `bmi270_start(m, block)?` gives it one, then `bmi270_acceleration(m)?` (g) and `bmi270_rotation(m)?` (degrees a second) have `.x .y .z`. That part has not run on a device.

**std/st7789**, colour screens on SPI: `s := st7789_open(spi, dc, reset, width, height, left, top, lying)?`, `st7789_fill(s, x, y, w, h, colour)?`, `st7789_draw(s, x, y, w, h, dots)?` with two bytes a dot, `st7789_colour(red, green, blue)`. [examples/chip/cardputer](../../examples/chip/cardputer) draws letters and curves with it.

## What was tried

The chip side runs on an ESP32-S3 with both parts; the recordings of `tests/bus` were made there. The Linux side was tested as far as the call of the system: no bus was there.
