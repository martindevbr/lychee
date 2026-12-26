# std/serial

Serial ports: boards, sensors, modems and everything behind a USB cable that is one. Windows, Linux and macOS. The calls are those of [std/net](net.md). To write a program into an ESP32 and see its output, use `lychee flash` and `lychee monitor` ([EMBEDDED.md](../EMBEDDED.md#onto-the-board)).

```
import "std/serial"

fn main() ! {
	for p in serial_ports() { println(p.name, p.usb, p.text) }
	p := serial_open("COM3", 115200)?
	serial_write(p, "status\n")?
	println(serial_read_line(p)?)
	serial_close(p)
}
```

```
serial_ports() []SerialPort                      .name .usb ("303a:1001" or "") .text .number (of the device)
serial_open(name str, speed int) !Serial         "COM3", "/dev/ttyACM0", or a USB id: "303a:1001"

serial_write[T](p Serial, data T) !              all of a str or a []byte
serial_read(p Serial, n int) !str                exactly n bytes
serial_read_some(p Serial) !str                  what there is, at least a byte
serial_read_line(p Serial) !str                  without "\n" or "\r\n"; at most 65536 bytes (SERIAL_LINE)
serial_wait(p Serial, ms int) !bool              whether there is something to read within ms
serial_timeout(p Serial, ms int) !               longest time of one call; 30000 at first, 0 is for ever
serial_clear(p Serial) !                         forgets what came and was not read

serial_speed(p Serial, speed int) !              what was written before goes out at the old speed
serial_lines(p Serial, dtr bool, rts bool) !     both are on after serial_open
serial_has_lines(p Serial) bool                  a pseudo terminal has none
serial_close(p Serial)                           both lines off
```

- **8 data bits, no parity, 1 stop bit, no flow control.** That is what nearly every device wants. Other forms are not there.
- **An error closes the port.** The exception is `timed out waiting for COM3` of a read: what came stays for the next call.
- **A port belongs to this program alone** while it is open, and to one thread: sent to another one it goes over to it, and copies left behind fail.
- **By USB id** the program finds the device wherever it is plugged in. With two of the same kind the error names both ports.
- **DTR and RTS** are on after opening, since some boards send nothing before. On boards with an ESP32 they lead to the reset: RTS alone holds the chip in reset, both on or both off leave it alone.
- **On Linux** the user has to be in the group of the device, often `dialout`; the error says so.
- The machine of the other side can be another program: on Linux the end of a pseudo terminal (`/dev/pts/3`) opens like a port.

Programs for WebAssembly and for chips have no serial ports to open; the port of the chip itself is `println` and `read_line`.
