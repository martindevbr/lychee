"""Do signatures and key exchanges take the same steps for every key? Linux x86-64 only.

Runs tests/tools/ct_trace.lych one instruction at a time with ptrace, for several keys, and
compares the address of every instruction and of every byte of memory that it touches. Equal
traces mean no branch and no address that depends on the key, in the whole operation as it was
compiled. It says nothing about instructions whose own time depends on their operands; the
division instructions, the known ones on x86-64, are counted.

Needs the Python module capstone (python3-capstone). From the repository root:

    python3 tests/tools/ct_trace.py [--program PATH]        about 25 minutes
    python3 tests/tools/ct_trace.py --only sign             one operation

Exit status 1 when two keys leave different traces, or when the operation that is expected to
differ does not.
"""
import argparse
import array
import ctypes
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time

import capstone
from capstone import x86

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LYCHEE = os.path.join(ROOT, "target", "release", "lychee")
libc = ctypes.CDLL(None, use_errno=True)
libc.ptrace.argtypes = [ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
libc.ptrace.restype = ctypes.c_long
TRACEME, CONT, STEP, GETREGS, SYSCALL, KILL = 0, 7, 9, 12, 24, 8
REGS = "r15 r14 r13 r12 rbp rbx r11 r10 r9 r8 rax rcx rdx rsi rdi orig_rax rip cs eflags rsp ss fs_base gs_base ds es fs gs".split()


class Regs(ctypes.Structure):
    _fields_ = [(n, ctypes.c_ulonglong) for n in REGS]


MD = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
MD.detail = True
M64 = (1 << 64) - 1


def decode(mem, rip):
    """The memory operands of the instruction at rip, as register names, and whether it divides."""
    mem.seek(rip)
    ins = next(MD.disasm(mem.read(15), rip), None)
    if ins is None:
        raise SystemExit("cannot decode the instruction at %#x" % rip)
    ops = []
    for o in ins.operands:
        if o.type == x86.X86_OP_MEM and ins.mnemonic != "lea" and not ins.mnemonic.startswith("nop"):
            base = ins.reg_name(o.mem.base) if o.mem.base else None
            index = ins.reg_name(o.mem.index) if o.mem.index else None
            disp = o.mem.disp + (rip + ins.size if base == "rip" else 0)
            if base == "rip":
                base = None
            fs = ins.reg_name(o.mem.segment) if o.mem.segment else None
            for r in (base, index):
                if r and r not in REGS:
                    raise SystemExit("register %s in %s" % (r, ins.op_str))
            ops.append((base, index, o.mem.scale, disp, fs == "fs"))
    return ops, ins.mnemonic in ("div", "idiv"), "%s %s" % (ins.mnemonic, ins.op_str)


KEYS = {
    "a": "5b" + os.urandom(31).hex(),
    "b": "00" + os.urandom(31).hex(),
    "one": "00" * 31 + "01",
    # The order of P-256 minus one: the largest key.
    "last": "ffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632550",
    "zeros": "0100000000000000f0000000000000000000000000000000000000000000000f",
}


# For P-384, 48 bytes: two random keys, the smallest and the largest.
KEYS384 = {
    "a": "5b" + os.urandom(47).hex(),
    "b": "00" + os.urandom(47).hex(),
    "one": "00" * 47 + "01",
    "last": "ffffffffffffffffffffffffffffffffffffffffffffffffc7634d81f4372ddf581a0db248b0a77aecec196accc52972",
}


def message(program, key, size):
    for n in range(100, 1000):
        if subprocess.run([program, "size", key, str(n)], stdout=subprocess.PIPE).stdout.strip() == size:
            return str(n)


def rsa_program(folder):
    """The program with a library that marks the part of an RSA signature that sees the key: the
    rest, a check of the signature, depends on its public numbers. The exponents are cut to 16 of
    their 256 digits, which all take the same steps; whole ones would take hours."""
    std = os.path.join(folder, "std")
    shutil.copytree(os.path.join(ROOT, "std"), std)
    path = os.path.join(std, "crypto_rsa_sign.lych")
    text = open(path, encoding="utf-8").read()
    line = "\tsig := __rsa_private(key, em)\n"
    assert text.count(line) == 1
    digits = "\tw := 16 * (k - 1) - 1\n"
    assert text.count(digits) == 1
    text = text.replace(digits, "\tw := 15\n")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.replace(line, '\t__eprint("begin\\n")\n%s\t__eprint("end\\n")\n' % line))
    out = os.path.join(folder, "ct-rsa")
    subprocess.run([LYCHEE, "build", os.path.join(ROOT, "tests", "tools", "ct_trace.lych"), "-o", out], check=True, stdout=subprocess.DEVNULL, env=dict(os.environ, LYCHEE_STD=std))
    for k in "ab":
        KEYS["rsa " + k] = subprocess.run(["openssl", "genrsa", "2048"], check=True, capture_output=True, text=True).stdout
    return out


def trace(program, what, key):
    secret = (KEYS384 if what == "sign384" else KEYS)[key]
    n = message(program, secret, b"102" if what == "sign384" else b"70") if what.startswith("sign") else "100"
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.dup2(w, 2)
        os.dup2(os.open("/dev/null", os.O_WRONLY), 1)
        # No random addresses, so that those of two runs can be compared.
        libc.personality(0x0040000)
        libc.ptrace(TRACEME, 0, None, None)
        os.execve(program, [program, what, secret, n], {})
    os.close(w)
    os.waitpid(pid, 0)
    regs = Regs()
    ref = ctypes.byref(regs)
    ptrace = libc.ptrace

    def at_write():
        """Runs to the next write to standard error, and past it."""
        while True:
            for _ in range(2):
                ptrace(SYSCALL, pid, None, None)
                _, st = os.waitpid(pid, 0)
                if os.WIFEXITED(st):
                    raise SystemExit("%s %s ended early" % (what, key))
            ptrace(GETREGS, pid, None, ref)
            if regs.orig_rax == 1 and regs.rdi == 2:
                return
    # The first write may be split: begin is over when its line end has come.
    text = b""
    while not text.endswith(b"begin\n"):
        at_write()
        text += os.read(r, 100)
    out = array.array("Q")
    code = {}
    divs = 0
    with open("/proc/%d/mem" % pid, "rb", 0) as mem:
        while True:
            ptrace(GETREGS, pid, None, ref)
            rip = regs.rip
            got = code.get(rip)
            if got is None:
                got = code[rip] = decode(mem, rip)
            out.append(rip)
            for base, index, scale, disp, fs in got[0]:
                a = disp
                if base:
                    a += getattr(regs, base)
                if index:
                    a += getattr(regs, index) * scale
                if fs:
                    a += regs.fs_base
                out.append(a & M64)
            divs += got[1]
            if got[2].startswith("syscall") and regs.rax == 1 and regs.rdi == 2:
                break
            ptrace(STEP, pid, None, None)
            os.waitpid(pid, 0)
    names = {k: v[2] for k, v in code.items()}
    os.kill(pid, signal.SIGKILL)
    os.waitpid(pid, 0)
    os.close(r)
    return out, divs, names


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--program")
    a.add_argument("--only")
    a = a.parse_args()
    bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        program = a.program and os.path.abspath(a.program)
        if not program:
            program = os.path.join(tmp, "ct")
            subprocess.run([LYCHEE, "build", os.path.join(ROOT, "tests", "tools", "ct_trace.lych"), "-o", program], check=True, stdout=subprocess.DEVNULL)
        for what, keys, same in [
            ("sign", ["a", "one", "last", "zeros", "b"], True),
            ("sign384", ["a", "one", "last", "b"], True),
            ("rsa", ["rsa a", "rsa b"], True),
            ("public", ["a", "one", "last", "zeros"], True),
            ("ecdh", ["a", "one", "last", "zeros"], True),
            ("x25519", ["a", "one", "last", "zeros"], True),
            ("x25519 base", ["a", "one", "last", "zeros"], True),
            ("hmac", ["a", "one"], True),
            ("aes", ["a", "one", "last"], True),
            ("chacha", ["a", "one", "last"], True),
            ("check", ["a", "b"], False),
        ]:
            if a.only and a.only != what:
                continue
            t = time.time()
            exe = rsa_program(tmp) if what == "rsa" else program
            first, divs, names = trace(exe, what, keys[0])
            differ = ""
            for k in keys[1:]:
                other, _, more = trace(exe, what, k)
                if other != first:
                    at = next((i for i, (x, y) in enumerate(zip(first, other)) if x != y), min(len(first), len(other)))
                    back = at
                    while back > 0 and first[back] not in names:
                        back -= 1
                    differ = "keys %s and %s part at entry %d, near %#x: %s" % (keys[0], k, at, first[back], names.get(first[back]))
                    break
            ok = (differ == "") == same
            bad += not ok
            print("%s %-7s %8d addresses, %d keys, %d divisions, %s (%.0f s)" % ("ok  " if ok else "FAIL", what, len(first), len(keys), divs, differ or "the same for all", time.time() - t), flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
