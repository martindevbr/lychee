"""std/wire between programs that are not alike, and the released versions of an interface.

    python tests/tools/wire_pairs.py [target/release/lychee.exe]

A program in node calls a native one; a native one calls a chip in the simulator; and this file, which has its own
few lines of docs/WIRE.md, talks to that chip and reads what it answers. Then an interface is released and changed.
"""

import os
import queue
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading

import children

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LYCHEE = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "target", "release", "lychee"))
ENV = dict(os.environ, LYCHEE=LYCHEE, LYCHEE_HOST="127.0.0.1")
wrong = 0


def check(what, ok, more=""):
    global wrong
    print(f"{'ok  ' if ok else 'FAIL'} {what}{'' if ok else ': ' + str(more)}", flush=True)
    wrong += not ok


def lychee(*args, **env):
    r = subprocess.run([LYCHEE, *args], cwd=ROOT, env=dict(ENV, **env), stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace").replace("\r", "")


def node():
    if not shutil.which("node"):
        print("skip node: it is not installed")
        return
    if subprocess.run(["node", "-e", "process.exit(typeof WebSocket === 'undefined' ? 1 : 0)"]).returncode:
        print("skip node: this one has no WebSocket (22 and later have)")
        return
    d = tempfile.mkdtemp(prefix="lychee-wire-")
    try:
        exe = os.path.join(d, "serve.exe")
        code, out = lychee("build", "tests/wire/serve.lych", "-o", exe)
        if code:
            return check("building the server", False, out)
        s = subprocess.Popen([exe], stdout=subprocess.PIPE, env=ENV, cwd=ROOT, preexec_fn=children.WITH_ME)
        try:
            port = s.stdout.readline().decode().strip()
            code, out = lychee("run", "--target", "wasm", "examples/browser/wire.lych", WIRE_URL=f"ws://127.0.0.1:{port}/")
        finally:
            s.kill()
            s.wait()
        want = "[5000, 12497500]\nA\nB\n10\n\"no name\"\n"
        check("node calls a server", code == 0 and out.startswith('Opened{text: "text of f", size: -5') and out.endswith(want), out)
    finally:
        shutil.rmtree(d, ignore_errors=True)


# ---- docs/WIRE.md once more, for a serial line ----

def number(v):
    out = b""
    while v > 127:
        out += bytes([v & 127 | 128])
        v >>= 7
    return out + bytes([v])


def zigzag(v):
    return number(v * 2 if v >= 0 else -v * 2 - 1)


def read_number(b, at):
    v = shift = 0
    while True:
        v |= (b[at] & 127) << shift
        shift += 7
        at += 1
        if b[at - 1] < 128:
            return v, at


def crc(b):
    c = 0xFFFF
    for x in b:
        c ^= x << 8
        for _ in range(8):
            c = (c << 1 ^ (0x1021 if c & 0x8000 else 0)) & 0xFFFF
    return c


def to_line(m):
    out = b"\x02"
    for x in m + struct.pack(">H", crc(m)):
        out += bytes([16, x + 64]) if x in (2, 4, 10, 13, 16) else bytes([x])
    return out + b"\n"


def from_line(line):
    out, i = b"", 1
    while i < len(line):
        if line[i] == 16:
            i += 1
            out += bytes([line[i] - 64])
        else:
            out += line[i:i + 1]
        i += 1
    return out[:-2] if crc(out[:-2]) == struct.unpack(">H", out[-2:])[0] else None


def chip(target):
    p = subprocess.Popen([LYCHEE, "run", "--target", target, "examples/chip/wire.lych"], cwd=ROOT, env=ENV, stdin=subprocess.PIPE, stdout=subprocess.PIPE, preexec_fn=children.WITH_ME)
    lines = queue.Queue()
    threading.Thread(target=lambda: [lines.put(x.rstrip(b"\r\n")) for x in p.stdout], daemon=True).start()

    def ask(m):
        p.stdin.write(to_line(m))
        p.stdin.flush()

    def answer():
        while True:
            x = lines.get(timeout=60)
            if x[:1] == b"\x02":
                return from_line(x)

    try:
        ask(b"LW\x01" + bytes(8))
        hello = answer()
        n, at = read_number(hello, 12)
        check(f"{target}: the greeting", hello[:3] == b"LW\x01" and hello[11] == 0 and hello[at:at + n].startswith(b"struct Device{name fn() !str;"), hello)
        p.stdin.write(b"a line for people\n\x02broken\n")
        ask(b"\x01\x01\x00\x00")
        check(f"{target}: a call after lines that are none", (x := answer()) == b"\x06\x01\x09lychee-c3", x)
        ask(b"\x01\x02\x01\x00" + zigzag(99) + b"\x01")
        check(f"{target}: a function that fails", (x := answer()) == b"\x07\x02\x12no light on pin 99", x)
        ask(b"\x01\x03\x02\x00" + zigzag(1) + zigzag(2))
        got = [answer(), answer(), answer()]
        ok = [x[:3] for x in got[:2]] == [b"\x02\x03\x02"] * 2 and got[2] == b"\x06\x03"
        ok = ok and [struct.unpack("<d", x[-9:-1])[0] for x in got[:2]] == [20.0, 20.25]
        check(f"{target}: a stream", ok, got)
        p.stdin.close()
        check(f"{target}: the end", p.wait(60) == 0)
    finally:
        p.kill()


def versions():
    d = tempfile.mkdtemp(prefix="lychee-wire-")
    try:
        path = os.path.join(d, "shapes.lych")
        with open(os.path.join(ROOT, "tests", "wire", "shapes.lych")) as f:
            src = f.read()

        def put(a, b):
            assert a in src
            with open(path, "w", newline="\n") as f:
                f.write(src.replace(a, b, 1))

        put("name str", "name str")
        code, out = lychee("wire", "release", path, "1.0", "both")
        check("a release", code == 0 and os.path.exists(os.path.join(d, "shapes.wire")), out)
        check("as it was", lychee("run", path) == (0, "ran\n"), lychee("run", path))
        put("name str", "name str\n\tnote ?str")
        check("a new field that may be none", lychee("run", path) == (0, "ran\n"), lychee("run", path))
        put("struct Api {", "struct Other {")
        code, out = lychee("check", path)
        check("an interface that has gone", code == 1 and "E054" in out and "has the interface Api" in out, out)
        put("name str", "name str\n\tnote str")
        code, out = lychee("check", path)
        check("a new field that has to be there", code == 1 and "E054" in out and "note ?str" in out, out)
        put("id int", "id float")
        code, out = lychee("check", path)
        check("a field with another type", code == 1 and "E054" in out and "Row.id: it was `int` and is `float`" in out, out)
        put("name str", "name str\n\tnote ?str")
        code, out = lychee("wire", "release", path, "1.0", "both")
        check("a release does not change", code == 1 and "does not change" in out, out)
        put("id int", "id int")
        with open(os.path.join(d, "shapes.wire"), "a") as f:
            f.write("\nrelease 2 nobody\nstruct {")
        code, out = lychee("check", path)
        check("a broken file of releases", code == 1 and "shapes.wire" in out, out)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    children.end_with_me()
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "gen_wire.py"), "--check"], capture_output=True, text=True)
    check("std/wire_shape.lych is what compiler/shape makes", r.returncode == 0, r.stdout + r.stderr)
    with open(os.path.join(ROOT, "docs", "WIRE.md"), encoding="utf-8") as f:
        doc = f.read()
    with open(os.path.join(ROOT, "tests", "wire_format.lych"), encoding="utf-8") as f:
        vectors = re.findall(r'(?:both\(.*, |line == )"([0-9a-f]+)"', f.read())
    lost = [v for v in vectors if f"`{v}`" not in doc]
    check(f"docs/WIRE.md has the {len(vectors)} vectors", len(vectors) > 20 and not lost, lost)
    versions()
    for target in ["esp32c3", "esp32s3"]:
        chip(target)
    code, out = lychee("run", "examples/wire/pc.lych")
    check("a program calls a chip", code == 0 and "connected to lychee-c3\nerror: no light on pin 99\n20.00 °C\n" in out and out.endswith("20.75 °C\n"), out)
    node()
    print(f"{wrong} failed")
    return wrong > 0


if __name__ == "__main__":
    sys.exit(main())
