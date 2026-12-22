"""Writes a program into the flash memory of the board (rom_serial.py names it) and runs it from there.

    python tests/tools/flash_run.py file.lych [seconds]

Uses esptool, whose place is in ESPTOOL when it is not on the PATH.
"""
import os
import subprocess
import sys
import tempfile
import time

import rom_serial
from wasm import ENV, ROOT, lyc


def run(path, seconds=30):
    """What the program sends after a reset, up to its end."""
    b = rom_serial.Board()
    try:
        b.connect()
    finally:
        b.close()
    with tempfile.TemporaryDirectory() as d:
        img = os.path.join(d, "a.bin")
        subprocess.run([lyc(), "build", "--target", "esp32s3", path, "-o", img], cwd=ROOT, check=True, stdout=subprocess.DEVNULL, env=ENV)
        subprocess.run([os.environ.get("ESPTOOL", "esptool"), "--port", b.p.port, "--chip", "esp32s3", "--baud", "921600", "write-flash", "0x0", img], check=True, stdout=subprocess.DEVNULL)
    b = rom_serial.Board()
    try:
        b.reset(False)
        out = b""
        end = time.time() + seconds
        while time.time() < end:
            out += b.read()
            if len(out) > 1 and out[-2] == 4:
                break
    finally:
        b.close()
    return out


if __name__ == "__main__":
    print(run(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 30).decode("latin-1"))
