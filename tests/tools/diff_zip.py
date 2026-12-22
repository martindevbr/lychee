"""std/zip against zipfile, which Python brings, and against archives made to do harm.

Directories of random files are packed by one and unpacked by the other, both ways. Then come
archives that lead out of the directory, through links, with sizes that lie, files that share
their bytes, names given twice or two names for one file: std/zip has to refuse each one, write
nothing outside, and say why.

    python tests/tools/diff_zip.py [--seed N] [--cases N]
"""
import io
import os
import random
import shutil
import struct
import sys
import tempfile
import zipfile

import lychdiff

PROGRAM = '''
import "std/zip"
import "std/fs"

fn main() ! {
	for line in split(read_file(args()[0])?, "\\n") {
		f := split(line, "|")
		if f[0] == "" { continue }
		if f[0] == "pack" {
			zip_dir(f[1], f[2]) catch e {
				println("no ${e}")
				continue
			}
		} else {
			unzip(f[1], f[2]) catch e {
				println("no ${e}")
				continue
			}
			z := zip_open(f[1])?
			for e in z.entries {
				if !ends_with(e.name, "/") && zip_read(z, e.name)? != read_file("${f[2]}/${e.name}")? { fail "zip_read and unzip differ" }
			}
			zip_close(z)
		}
		println("ok")
	}
}
'''


def tree(rnd, root):
    names = ["a", "b.txt", "sub", "deep", "ünï.txt", ".hidden", "with space", "x" * 30]
    dirs = [root]
    os.makedirs(root)
    for _ in range(rnd.randrange(12)):
        p = os.path.join(rnd.choice(dirs), rnd.choice(names) + str(rnd.randrange(9)))
        if os.path.exists(p):
            continue
        if rnd.random() < 0.3:
            os.mkdir(p)
            dirs.append(p)
        else:
            n = rnd.choice([0, 1, 100, 5000, 400000])
            d = bytes(rnd.getrandbits(8) for _ in range(n)) if rnd.random() < 0.3 else bytes(rnd.choice(b"abc \n") for _ in range(n))
            with open(p, "wb") as f:
                f.write(d)


def look(root):
    """Every file with its bytes and every empty directory below root."""
    out = {}
    for d, dirs, files in os.walk(root):
        rel = os.path.relpath(d, root).replace("\\", "/")
        if not dirs and not files and rel != ".":
            out[rel + "/"] = b""
        for f in files:
            with open(os.path.join(d, f), "rb") as h:
                out[(rel + "/" + f).removeprefix("./")] = h.read()
    return out


def archive(entries, **kw):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", kw.get("method", zipfile.ZIP_DEFLATED)) as z:
        for name, data in entries:
            i = zipfile.ZipInfo("x")
            i.filename = name
            i.compress_type = kw.get("method", zipfile.ZIP_DEFLATED)
            i.external_attr = kw.get("mode", 0o100644) << 16
            z.writestr(i, data)
    return b.getvalue()


def patch(data, find, off, new, last=False):
    at = data.rindex(find) if last else data.index(find)
    return data[:at + off] + new + data[at + off + len(new):]


def hostile():
    """(what, archive, a word of the answer)."""
    for name in ["../out.txt", "a/../../out.txt", "/out.txt", "a//b", "./a", "..", "a\\..\\..\\out.txt", "\\out.txt", "C:out.txt", "C:/out.txt", "a\nb", "a/./b", "../"]:
        yield "name " + repr(name), archive([("fine.txt", b"1"), (name, b"" if name.endswith("/") else b"x")]), "not safe"
    if os.name == "nt":
        for name in ["nul", "a/CON.txt", "com1", "a.", "b ", "a:b", "what?"]:
            yield "name " + name, archive([(name, b"x")]), "not safe"
    good = archive([("a.txt", b"hello" * 100), ("b.txt", b"world" * 50)])
    yield "bomb", archive([("%d" % i, bytes(120000000)) for i in range(10)]), "unpacks to more"
    small = patch(good, b"PK\x01\x02", 24, struct.pack("<I", 10))
    yield "more than its size", small, "more than 10 bytes"
    yield "less than its size", patch(good, b"PK\x01\x02", 24, struct.pack("<I", 1000)), "checksum"
    yield "wrong checksum", patch(good, b"PK\x01\x02", 16, b"\0\0\0\0"), "checksum"
    yield "same bytes twice", patch(good, b"PK\x01\x02", 42, struct.pack("<I", 0), True), "overlaps"
    yield "another name in the header", patch(good, b"a.txt", 0, b"z.txt"), "another name"
    yield "twice", archive([("a.txt", b"1"), ("b.txt", b"2")]).replace(b"b.txt", b"a.txt"), "twice"
    yield "encrypted", patch(good, b"PK\x01\x02", 8, b"\x01"), "encrypted"
    yield "unknown method", patch(good, b"PK\x01\x02", 10, b"\x63"), "not supported"
    yield "bzip2", archive([("a", b"x" * 99)], method=zipfile.ZIP_BZIP2), "not supported"
    yield "cut", good[:-30], "not a zip"
    yield "no archive", b"hello", "not a zip"
    yield "empty", b"", "not a zip"
    yield "list too long", patch(good, b"PK\x05\x06", 12, b"\xff\xff\xff\x7f"), "does not fit"
    yield "more files than the list", patch(good, b"PK\x05\x06", 10, b"\x03\x00"), "does not fit"


def main():
    a = lychdiff.parser(__doc__.split("\n")[0], 60).parse_args()
    rnd = random.Random(a.seed)
    rep = lychdiff.Report("std/zip")
    tmp = tempfile.mkdtemp(prefix="lychee-zip-")
    try:
        lines, checks = [], []
        for i in range(a.cases):
            src, arc, dst = (os.path.join(tmp, "%s%d" % (k, i)) for k in ("src", "arc", "dst"))
            tree(rnd, src)
            if i % 2:
                lines.append("pack|%s|%s" % (src, arc))

                def packed(got, src=src, arc=arc, dst=dst):
                    if got != "ok":
                        return got, "ok"
                    with zipfile.ZipFile(arc) as z:
                        bad = z.testzip()
                        os.mkdir(dst)
                        z.extractall(dst)
                    return (bad, look(dst)), (None, look(src))
                checks.append(("packed by std/zip", src, packed))
            else:
                with zipfile.ZipFile(arc, "w", rnd.choice([zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED])) as z:
                    z.comment = rnd.choice([b"", b"PK\x05\x06 a comment" * 3])
                    for name, data in look(src).items():
                        # force_zip64 writes the sizes of a file in the way of large ones.
                        with z.open(zipfile.ZipInfo(name), "w", force_zip64=rnd.random() < 0.3) as f:
                            f.write(data)
                if rnd.random() < 0.3:
                    with open(arc, "rb") as f:
                        d = f.read()
                    with open(arc, "wb") as f:
                        f.write(b"#!/bin/sh\nexit\n" + d)
                lines.append("unzip|%s|%s" % (arc, dst))
                checks.append(("packed by zipfile", src, lambda got, src=src, dst=dst: ((got, look(dst)), ("ok", look(src)))))
        for k, (what, data, word) in enumerate(hostile()):
            arc, dst = os.path.join(tmp, "bad%d" % k), os.path.join(tmp, "t%d" % k, "in")
            os.makedirs(dst)
            with open(arc, "wb") as f:
                f.write(data)
            lines.append("unzip|%s|%s" % (arc, dst))

            def refused(got, dst=dst, word=word):
                outside = [n for n in os.listdir(os.path.dirname(dst)) if n != "in"]
                return (word in got and got.startswith("no "), outside, got if word not in got else ""), (True, [], "")
            checks.append(("hostile: " + what, what, refused))
        if os.name != "nt":
            # A link in the directory that leads out, and one where a file goes.
            dst, out = os.path.join(tmp, "links"), os.path.join(tmp, "target")
            os.mkdir(dst)
            os.mkdir(out)
            os.symlink(out, os.path.join(dst, "sub"))
            arc = os.path.join(tmp, "linked")
            with open(arc, "wb") as f:
                f.write(archive([("sub/x", b"x")]))
            lines.append("unzip|%s|%s" % (arc, dst))
            checks.append(("through a link", "sub/x", lambda got, out=out: (("no directory" in got, os.listdir(out)), (True, []))))
            victim = os.path.join(tmp, "victim")
            with open(victim, "w") as f:
                f.write("safe")
            dst2 = os.path.join(tmp, "links2")
            os.mkdir(dst2)
            os.symlink(victim, os.path.join(dst2, "f"))
            arc = os.path.join(tmp, "linked2")
            with open(arc, "wb") as f:
                f.write(archive([("f", b"new")]))
            lines.append("unzip|%s|%s" % (arc, dst2))
            checks.append(("a link replaced", "f", lambda got: ((got, open(victim).read(), open(os.path.join(dst2, "f")).read()), ("ok", "safe", "new"))))
        got = lychdiff.run_lychee(a.lychee, "zip", PROGRAM, lines)
        if len(got) != len(lines):
            rep.check("answers", "", len(got), len(lines))
        for (kind, case, check), line in zip(checks, got):
            g, w = check(line)
            rep.check(kind, case, str(g)[:600] if g != w else "", str(w)[:300] if g != w else "")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    rep.finish()


if __name__ == "__main__":
    sys.exit(main())
