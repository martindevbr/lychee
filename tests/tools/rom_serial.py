"""Speaks to the boot code of an ESP32-S3 over its serial port: puts a program into RAM and starts it.

The board is named by the environment, so that no tool ever writes to another one:

    LYCHEE_BOARD=COM4/1c:db:d4:00:00:00     serial port / MAC address of the chip

    python tests/tools/rom_serial.py                  asks the chip who it is
    python tests/tools/rom_serial.py file.ram [s]     loads the file and prints what comes, for s seconds

What is written here goes to RAM only. Needs pyserial.
"""
import os
import struct
import sys
import time

import serial
import serial.tools.list_ports

SYNC, MEM_BEGIN, MEM_END, MEM_DATA, READ_REG, SPEED = 0x08, 0x05, 0x06, 0x07, 0x0A, 0x0F
BLOCK = 0x1800
FAST = 921600


class Board:
    def __init__(self, name=None):
        name = name or os.environ.get("LYCHEE_BOARD", "")
        if "/" not in name:
            sys.exit("no board: set LYCHEE_BOARD=PORT/MAC")
        port, self.mac = name.split("/")
        self.p = serial.Serial()
        self.p.port = port
        self.p.baudrate = 115200
        self.p.timeout = 0.2
        # Neither line may pull at the chip when the port opens.
        self.p.dtr = self.p.rts = False
        # The USB port of the chip itself, without a converter: other resets, no baud rate.
        self.usb = any(p.device == port and (p.vid, p.pid) == (0x303A, 0x1001) for p in serial.tools.list_ports.comports())
        self.p.open()
        self.p.set_buffer_size(rx_size=1 << 20)
        self.left = b""

    def close(self):
        self.p.close()

    # RTS holds the chip in reset, DTR pulls GPIO 0, which then means "wait for a program".
    def reset(self, download):
        p = self.p
        if self.usb:
            # The chip follows the order of the two lines: DTR alone asks for the boot code.
            p.rts = p.dtr = False
            time.sleep(0.1)
            if download:
                p.dtr = True
                time.sleep(0.1)
                p.rts = True
                p.dtr = False
                p.rts = True
            else:
                p.rts = True
            time.sleep(0.1)
            p.dtr = p.rts = False
            return
        p.baudrate = 115200
        p.dtr = False
        p.rts = True
        time.sleep(0.1)
        if download:
            p.dtr = True
        p.rts = False
        time.sleep(0.05)
        p.dtr = False

    def send(self, op, data=b"", check=0):
        b = struct.pack("<BBHI", 0, op, len(data), check) + data
        self.p.write(b"\xc0" + b.replace(b"\xdb", b"\xdb\xdd").replace(b"\xc0", b"\xdb\xdc") + b"\xc0")

    def answer(self, op, seconds=3):
        """Value and data of the answer to op, or None."""
        end = time.time() + seconds
        got = b""
        while time.time() < end:
            got += self.p.read(max(1, self.p.in_waiting))
            while got.count(b"\xc0") >= 2:
                a = got.index(b"\xc0")
                z = got.index(b"\xc0", a + 1)
                body = got[a + 1:z].replace(b"\xdb\xdc", b"\xc0").replace(b"\xdb\xdd", b"\xdb")
                if len(body) >= 8 and body[0] == 1 and body[1] == op:
                    self.left = got[z + 1:]
                    return struct.unpack("<I", body[4:8])[0], body[8:]
                got = got[z:] if not body else got[z + 1:]
        return None

    def ask(self, op, data=b"", check=0, seconds=3):
        self.send(op, data, check)
        r = self.answer(op, seconds)
        if r is None:
            raise RuntimeError(f"the chip did not answer command {op}")
        if r[1][:1] != b"\0":
            raise RuntimeError(f"the chip refused command {op}: {r[1].hex()}")
        return r[0]

    def connect(self):
        """Into the boot code, and sure that it is the right chip."""
        for _ in range(5):
            self.reset(True)
            time.sleep(0.05)
            self.p.reset_input_buffer()
            for _ in range(5):
                self.send(SYNC, b"\x07\x07\x12\x20" + 32 * b"\x55")
                if self.answer(SYNC, 0.15):
                    break
            else:
                continue
            break
        else:
            raise RuntimeError("the chip does not answer")
        # It answers a sync eight times.
        time.sleep(0.05)
        self.p.reset_input_buffer()
        lo, hi = self.ask(READ_REG, struct.pack("<I", 0x60007044)), self.ask(READ_REG, struct.pack("<I", 0x60007048))
        mac = ":".join(f"{b:02x}" for b in struct.pack(">HI", hi & 0xFFFF, lo))
        if mac != self.mac.lower():
            sys.exit(f"this is another board: {mac}")
        return mac

    def speed(self, baud):
        if self.usb:
            return
        self.ask(SPEED, struct.pack("<II", baud, 0))
        self.p.baudrate = baud
        time.sleep(0.02)
        self.p.reset_input_buffer()

    def load(self, image):
        """Puts the parts of an image (compiler/xtensa/image.lych) into RAM and starts it."""
        assert image[0] == 0xE9
        entry, = struct.unpack_from("<I", image, 4)
        at = 24
        for _ in range(image[1]):
            addr, size = struct.unpack_from("<II", image, at)
            at += 8
            if not 0x3FC88000 <= addr <= addr + size <= 0x3FD00000:
                sys.exit(f"a part of the image is not for RAM: {addr:#x}")
            n = (size + BLOCK - 1) // BLOCK
            self.ask(MEM_BEGIN, struct.pack("<IIII", size, n, BLOCK, addr))
            for k in range(n):
                d = image[at + k * BLOCK:at + min(size, (k + 1) * BLOCK)]
                check = 0xEF
                for b in d:
                    check ^= b
                self.ask(MEM_DATA, struct.pack("<IIII", len(d), k, 0, 0) + d, check)
            at += size
        self.ask(MEM_END, struct.pack("<II", 0, entry))

    def read(self):
        d = self.left + self.p.read(max(1, self.p.in_waiting))
        self.left = b""
        return d


def main():
    b = Board()
    try:
        print(b.connect(), flush=True)
        if len(sys.argv) > 1:
            b.speed(FAST)
            with open(sys.argv[1], "rb") as f:
                b.load(f.read())
            end = time.time() + float(sys.argv[2] if len(sys.argv) > 2 else 3)
            while time.time() < end:
                sys.stdout.write(b.read().decode("latin-1"))
                sys.stdout.flush()
    finally:
        b.close()


if __name__ == "__main__":
    main()
