"""The machine code routines of compiler/x64/crypto_code.lych touch nothing outside the memory they are given.

    python tests/tools/stub_bounds.py

LYCHEE_INTERP=check cannot see them: the interpreter runs their versions in Lychee. Here each
routine runs with every buffer against a page that cannot be touched, once with the page right
after the buffer and once right before it, for many lengths. One byte too far ends the process.
Windows or Linux, x86-64. On Linux, routines whose instructions the processor lacks are left out.
"""

import ctypes
import pathlib
import re
import struct
import subprocess
import sys

SRC = (pathlib.Path(__file__).parents[2] / "compiler" / "x64" / "crypto_code.lych").read_text(encoding="utf-8")
PAGE = 4096
WINDOWS = sys.platform == "win32"
# As in diff_stubs.py: loads the arguments and the kept registers from a block and calls. Linux
# passes the block in rdi and lets rsi and rdi change.
CALLER = bytes.fromhex(
    ("" if WINDOWS else "4889f9") + "53565755415441554156415751"
    "488b5928488b7130488b7938488b69404c8b61484c8b69504c8b71584c8b7960"
    "488b01488b51104c8b41184c8b4920488b4908ffd0"
    "59415f415e415d415c5d5f5e5bc3")


def code_of(name):
    return bytes.fromhex(re.search(r'^const XC_%s = "([0-9a-f\n]+)"' % name.upper(), SRC, re.M).group(1))


if WINDOWS:
    K = ctypes.WinDLL("kernel32")
    K.VirtualAlloc.restype = ctypes.c_void_p
    K.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_uint32]

    def pages(size, how):
        return K.VirtualAlloc(None, size, 0x3000, {"none": 1, "rw": 4, "run": 0x40}[how])

    def close(p, size):
        old = ctypes.c_uint32()
        K.VirtualProtect(ctypes.c_void_p(p), ctypes.c_size_t(size), 1, ctypes.byref(old))
else:
    C = ctypes.CDLL(None)
    C.mmap.restype = ctypes.c_void_p
    C.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_long]

    def pages(size, how):
        return C.mmap(None, size, {"none": 0, "rw": 3, "run": 7}[how], 0x22, -1, 0)

    def close(p, size):
        C.mprotect(ctypes.c_void_p(p), ctypes.c_size_t(size), 0)


class Room:
    """Memory between two closed pages, used again for each case."""

    def __init__(self, most):
        self.size = (most + PAGE - 1) // PAGE * PAGE
        p = pages(self.size + 2 * PAGE, "rw")
        close(p, PAGE)
        close(p + PAGE + self.size, PAGE)
        self.base = p + PAGE

    def give(self, data, at_end):
        p = self.base + (self.size - len(data) if at_end else 0)
        ctypes.memmove(p, data, len(data))
        return p


def main(name):
    code, at = pages(1 << 16, "run"), {}
    for i, (n, b) in enumerate((("caller", CALLER), (name, code_of(name)))):
        ctypes.memmove(code + i * 32768, b, len(b))
        at[n] = code + i * 32768
    call = ctypes.CFUNCTYPE(None, ctypes.c_void_p)(at["caller"])

    def run(*args):
        regs = (ctypes.c_uint64 * 13)(at[name], *args, *[0] * (12 - len(args)))
        call(ctypes.addressof(regs))

    rooms = [Room(1 << 20) for _ in range(7)]
    cases = 0
    for end in (True, False):
        def buf(i, size, fill=b"\x01"):
            return rooms[i].give((fill * size)[:size], end)

        def words(i, ws):
            return rooms[i].give(struct.pack("<%dQ" % len(ws), *ws), end)

        ones = struct.pack("<d", 1.0)
        for n in range(1, 40):
            if name == "aes_ctr":
                for rounds in (10, 14):
                    run(words(0, [buf(1, 16 * rounds + 16), rounds, buf(2, 16), buf(3, 16 * n), buf(4, 16 * n), n]))
            elif name == "gcm_key":
                for rounds, size in ((10, 16), (14, 32)):
                    run(buf(0, size), rounds, buf(1, 304), buf(2, 512))
            elif name == "gcm_wide":
                for rounds in (10, 14):
                    for seal in (0, 1):
                        run(words(0, [buf(1, 16 * rounds + 16), rounds, buf(2, 16), buf(3, 256 * n), buf(4, 256 * n), n, buf(5, 16), buf(6, 512), seal]))
            elif name == "ghash":
                run(buf(0, 16), buf(1, 64), buf(2, 16 * n), n)
            elif name == "sha256":
                run(buf(0, 32), buf(1, 64 * n), n)
            elif name == "sha512":
                run(buf(0, 64), buf(1, 128 * n), n)
            elif name == "chacha20":
                run(buf(0, 64), buf(1, 512 * n), buf(2, 512 * n), n)
            elif name == "poly1305":
                run(buf(0, 40), buf(1, 16 * n), n, n & 1)
            elif name == "poly1305_wide":
                run(buf(0, 40), buf(1, 64 + 128 * (n - 1)), n - 1)
            elif name == "chacha20_poly1305":
                run(words(0, [buf(1, 64), buf(2, 512 * n), buf(3, 512 * n), n, buf(4, 40), buf(5, 512 * n)]))
            elif name == "x25519_base":
                run(buf(0, 32), buf(1, 64, bytes([(n + 247) & 255, n % 9])), buf(2, 256 * 96))
            elif name in ("fe_mul", "fe_add", "fe_sub"):
                run(buf(0, 32), buf(1, 32), buf(2, 32))
            elif name == "p256_double":
                run(buf(0, 96), buf(1, 96), n)
            elif name == "p256_add":
                run(buf(0, 96), buf(1, 96), buf(2, 96, b"\x02"), n & 1)
            elif name == "p256_base":
                run(buf(0, 96), buf(1, 32, bytes([n * 6])), buf(2, 960 * 64), buf(3, 32))
            elif name in ("x25519", "x25519_adx"):
                run(buf(0, 32), buf(1, 32), buf(2, 32))
            elif name == "rsa_enter":
                k = 8 * n
                ones64 = (1 << 64) - 1
                run(buf(0, 16 * k), words(1, [1] + [0] * (k - 1)), words(2, [ones64] * k), k)
            elif name in ("mont_mul", "mod_add", "mod_sub", "rsa_mul"):
                ks = [n + 1] if name == "mont_mul" else [8 * n] if name == "rsa_mul" else [4, 6]
                for k in ks:
                    size = (5 * k + 7) * 8
                    m = rooms[3].base + (rooms[3].size - size if end else 0)
                    # n of all ones, whose -1/n is 1.
                    head = [1, k, 2 * (n & 1) if k == 4 and able("x25519_adx") else 0, m + (5 + 3 * k) * 8, 0] + [(1 << 64) - 1] * k + [1] * (4 * k + 2)
                    run(buf(0, 8 * k), buf(1, 8 * k), buf(2, 8 * k), words(3, head))
                    if name == "rsa_mul":
                        a = buf(1, 8 * k)
                        run(buf(0, 8 * k), a, a, words(3, head))
            elif name == "dot":
                run(buf(0, 8 * n, ones), buf(1, 8 * n, ones), n)
            elif name == "axpy":
                run(buf(0, 8 * n, ones), buf(1, 8 * n, ones), n, 1 << 62)
            elif name == "rot":
                run(buf(0, 8 * n, ones), buf(1, 8 * n, ones), n, buf(2, 16, ones))
            elif name == "amax":
                run(buf(0, 8 * n, ones), n)
                run(buf(0, 8 * n), n)
            elif name == "over":
                run(buf(0, 8 * n, ones), n, 1 << 62)
            elif name == "fft4":
                # The first pass of a transform of 8 n numbers, and the last one.
                run(words(0, [buf(1, 128 * n, ones), 16, 32 * n, buf(2, 128 * n, ones), 32 * n, buf(3, 96 * n, ones), 48, 2 * n]))
                run(words(0, [buf(1, 128 * n, ones), 64, 16, buf(2, 128 * n, ones), 32 * n, buf(3, 48, ones), 0, 2 * n]))
            elif name == "total":
                run(buf(0, 32 * n, ones), 4 * n, 1 << 62, buf(1, 64, ones))
            elif name == "moment":
                run(words(0, [buf(1, 32 * n, ones), buf(2, 32 * n, ones), 4 * n, 0, 0, buf(3, 96, ones)]))
            elif name == "both":
                run(words(0, [buf(1, 32 * n, ones), 8 * n, n, buf(2, 8 * n, ones), buf(3, 8 * n, ones), buf(4, 32, ones), buf(5, 32, ones)]))
            elif name == "flip":
                for w in (4, 12):
                    run(words(0, [buf(1, 32 * n * 8 * w), 8 * w, buf(2, 8 * w * 32 * n), 32 * n, 4 * n, w]))
            elif name == "pair_run":
                for off in (0, 1, 7, 14):
                    run(buf(0, n + off), n, off, 0x0202)
                    run(buf(0, n + off), n, off, 0x0101)
            elif name == "case_run":
                run(buf(0, n // 16 * 16), buf(1, n // 16 * 16), n, 97)
            elif name == "pack_singles":
                run(buf(0, 4 * n), buf(1, 8 * n, ones), n)
            elif name == "peak":
                run(buf(0, 8 * n), buf(1, 8 * n, ones), n, 1 << 62)
            elif name == "rots":
                for stride in (128, 160, -128):
                    size = 128 + abs(stride) * n
                    run(buf(0, size, ones) + (size - 128 if stride < 0 else 0), stride % (1 << 64), buf(1, 16 * n, ones), n)
            elif name == "gemm":
                for panels, blocks in ((1, 1), (3, 2)):
                    run(words(0, [n, buf(1, 32 * n * blocks, ones), 8 * n, buf(2, 96 * n * panels, ones), 96 * n, 96, buf(3, 384 * panels * blocks, ones), 96 * panels, panels, blocks, 0]))
            cases += 1
    print("%-9s %d cases" % (name, cases))


NEEDS = {**{n: "adx" for n in ("x25519_adx", "x25519_base", "fe_mul", "p256_double", "p256_add", "p256_base", "rsa_mul", "rsa_enter")}, "aes_ctr": "aes", "gcm_key": "pclmulqdq", "gcm_wide": "vaes", "poly1305_wide": "avx2", "chacha20_poly1305": "avx2", "ghash": "pclmulqdq", "sha256": "sha_ni", "chacha20": "avx2", "gemm": "fma", "dot": "fma", "axpy": "fma", "rot": "fma", "rots": "fma", "amax": "fma", "peak": "fma", "over": "fma", "flip": "fma", "both": "fma", "total": "fma", "moment": "fma", "fft4": "fma"}


def able(name):
    if WINDOWS or name not in NEEDS:
        return True
    flags = pathlib.Path("/proc/cpuinfo").read_text().split("flags", 1)[1].split("\n", 1)[0].split()
    return NEEDS[name] in flags


NAMES = ["aes_ctr", "gcm_key", "gcm_wide", "poly1305_wide", "chacha20_poly1305", "ghash", "sha256", "sha512", "chacha20", "poly1305", "x25519", "x25519_adx", "x25519_base", "fe_mul", "fe_add", "fe_sub", "p256_double", "p256_add", "p256_base", "mont_mul", "rsa_mul", "rsa_enter", "mod_add", "mod_sub", "gemm", "dot", "axpy", "rot", "rots", "amax", "peak", "over", "flip", "both", "total", "moment", "fft4", "pair_run", "case_run", "pack_singles"]

if __name__ == "__main__":
    if len(sys.argv) > 1:
        main(sys.argv[1])
    else:
        names = [n for n in NAMES if able(n)]
        bad = [n for n in names if subprocess.run([sys.executable, __file__, n]).returncode != 0]
        print("machine code: %d routines, %d went outside their memory %s" % (len(names), len(bad), " ".join(bad)))
        sys.exit(len(bad) > 0)
