"""Runs bench.c on the board, built with the xtensa gcc of Espressif, for a comparison with Lychee.

    python tests/tools/board/bench_c.py DIRECTORY_WITH_xtensa-esp32s3-elf-gcc

Nothing of that compiler is part of Lychee. LYCHEE_BOARD names the board, see rom_serial.py.
"""
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import board

LINK = """
ENTRY(start)
ets_printf = 0x400005d0;
SECTIONS {
  .text 0x40380000 : { *(.literal*) *(.text*) }
  .data 0x3FCA0000 : { *(.rodata*) *(.data*) . = ALIGN(4); }
  .bss : { _bss_start = .; *(.bss*) *(COMMON) . = ALIGN(4); _bss_end = .; }
}
"""


def image(elf):
    """The parts of an ELF file as an image for RAM; code goes to its address for data."""
    entry, phoff = struct.unpack_from("<II", elf, 24)
    n, = struct.unpack_from("<H", elf, 44)
    parts = []
    for k in range(n):
        kind, off, addr, _, size = struct.unpack_from("<IIIII", elf, phoff + 32 * k)
        if kind == 1 and size:
            if addr >= 0x40000000:
                addr -= 0x6F0000
            parts.append((addr, elf[off:off + size].ljust((size + 3) & -4, b"\0")))
    out = struct.pack("<BBBBI", 0xE9, len(parts), 2, 0x40, entry) + bytes(16)
    for addr, data in parts:
        out += struct.pack("<II", addr, len(data)) + data
    return out


def main():
    gcc = os.path.join(sys.argv[1], "xtensa-esp32s3-elf-gcc")
    print("| | " + " | ".join(["-O2, 64 bits", "-Os, 64 bits", "-O2, 32 bits", "-Os, 32 bits"]) + " |  (cycles at 160 MHz)")
    rows = {}
    runs = board.runs()
    try:
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "l.ld"), "w") as f:
                f.write(LINK)
            for num in ("long long", "int"):
                for opt in ("-O2", "-Os"):
                    elf = os.path.join(d, "a.elf")
                    subprocess.run([gcc, opt, "-DNUM=" + num, "-mlongcalls", "-ffreestanding", "-nostdlib", "-Wl,--no-warn-rwx-segments", "-T", os.path.join(d, "l.ld"), os.path.join(HERE, "bench.c"), "-lgcc", "-o", elf], check=True)
                    with open(elf, "rb") as f:
                        out, _ = runs.image(image(f.read()), None, 20)
                    for line in out.decode("latin-1").split("\n"):
                        p = line.split()
                        if len(p) == 3:
                            rows.setdefault(p[0], []).append(int(p[1]) * 160)
    finally:
        runs.close()
    for name, cells in rows.items():
        print(f"| `{name}` | " + " | ".join(f"{c:,}" for c in cells) + " |")


if __name__ == "__main__":
    main()
