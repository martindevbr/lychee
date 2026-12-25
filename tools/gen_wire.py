"""Writes std/wire_shape.lych from compiler/shape: the rule for versions is one text, used by the
compiler (which the last release has to build, with its own library) and by programs.

    python tools/gen_wire.py            writes it
    python tools/gen_wire.py --check    fails when it is not what it would write
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
FILES = ["shape", "fit", "turn"]
OUT = ROOT / "std" / "wire_shape.lych"

HEAD = """// Part of std/wire: the types of another version of a program, whether they fit, and values turned from one into the other.
//
// Made by tools/gen_wire.py from compiler/shape. Change those files, not this one.
"""


def main():
    parts, names = [], set()
    for f in FILES:
        text = (ROOT / "compiler" / "shape" / (f + ".lych")).read_text(encoding="utf-8")
        text = "\n".join(l for l in text.split("\n") if not l.startswith("import "))
        parts.append(text.strip("\n"))
        names |= set(re.findall(r"^(?:fn|struct|const|enum) (\w+)", text, re.M))
    body = "\n\n".join(parts)
    while "\n\n\n" in body:
        body = body.replace("\n\n\n", "\n\n")

    def new(m):
        n = m.group(0)
        if n not in names:
            return n
        bare = n.lstrip("_")
        return "__WIRE_" + bare if bare.isupper() else "__Wire" + bare if bare[0].isupper() else "__wire_" + bare.removeprefix("shape_")

    body = re.sub(r"(?<![\w.\"'])\w+(?![\w\"'])", new, body)
    body = re.sub(r"\bfloat_bits\(", "__float_bits(", body)
    out = HEAD + "\n" + body + "\n"
    if "--check" in sys.argv:
        if OUT.read_text(encoding="utf-8") != out:
            sys.exit("std/wire_shape.lych is not made from compiler/shape as it is: run python tools/gen_wire.py")
        return
    OUT.write_text(out, encoding="utf-8", newline="\n")


main()
