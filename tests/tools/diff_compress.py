"""Differential test of std/compress against zlib, which Python brings.

Texts, repetitions, random bytes and files of this repository are packed by std/compress and
unpacked by zlib, and packed by zlib at every level and strategy and unpacked by std/compress,
whole and in pieces of random sizes. Then packed data is damaged, or made of random bits: both
have to accept the same inputs, and give the same bytes.

    python tests/tools/diff_compress.py [--seed N] [--cases N]
"""
import gzip
import os
import random
import zlib

import lychdiff

PROGRAM = lychdiff.HEX_HELPERS + r'''
import "std/compress"
import "std/fs"

// Unpacks in pieces of the sizes given, over and over.
fn by_pieces(format str, data str, sizes []str) !str {
	u := unpacker(format)
	out := ""
	at := 0
	k := 0
	while at < len(data) {
		n := parse_int(sizes[k % len(sizes)])?
		out += unpack(u, data[at..min(at + n, len(data))])?
		at += n
		k += 1
	}
	unpack_end(u)?
	return out
}

fn pack_pieces(format str, data str, sizes []str) !str {
	p := packer(format)
	out := ""
	at := 0
	k := 0
	while at < len(data) {
		n := parse_int(sizes[k % len(sizes)])?
		out += pack(p, data[at..min(at + n, len(data))])
		at += n
		k += 1
	}
	return out + pack_end(p)
}

fn whole(format str, data str) !str {
	if format == "gzip" { return gunzip(data) }
	if format == "zlib" { return zlib_decompress(data) }
	return inflate(data)
}

fn pack_whole(format str, data str) str {
	if format == "gzip" { return gzip(data) }
	if format == "zlib" { return zlib_compress(data) }
	return deflate(data)
}

fn answer(r str) str { return "ok ${tohex(r)}" }

fn word(e str) str {
	if contains(e, "cut short") { return "short" }
	return "bad"
}

fn main() ! {
	for line in split(read_file(args()[0])?, "\n") {
		f := split(line, " ")
		data := unhex(f[3])
		if f[0] == "pack" {
			println(tohex(pack_whole(f[1], data)))
		} else if f[0] == "packs" {
			println(tohex(pack_pieces(f[1], data, split(f[2], ","))?))
		} else if f[0] == "unpack" {
			println(answer(whole(f[1], data) catch e {
				println(word(e))
				continue
			}))
		} else {
			println(answer(by_pieces(f[1], data, split(f[2], ",")) catch e {
				println(word(e))
				continue
			}))
		}
	}
}
'''

BITS = {"gzip": 31, "zlib": 15, "deflate": -15}


def sources(rnd):
    out = []
    for d in ("std", "docs", "assets"):
        p = os.path.join(lychdiff.ROOT, d)
        for f in sorted(os.listdir(p)):
            q = os.path.join(p, f)
            if os.path.isfile(q):
                out.append(q)
    return out


def some_data(rnd, files):
    kind = rnd.randrange(8)
    n = rnd.choice([0, 1, 2, 3, 10, 300, 5000, 40000, 100000])
    n = rnd.randrange(n + 1)
    if kind == 0:
        return os.urandom(0) + bytes(rnd.getrandbits(8) for _ in range(n))
    if kind == 1:
        return bytes([rnd.randrange(256)]) * n
    if kind == 2:
        return bytes(rnd.choice(b"abcd") for _ in range(n))
    if kind == 3:
        unit = bytes(rnd.getrandbits(8) for _ in range(rnd.choice([2, 7, 8, 9, 258, 259, 32767, 32768, 32769])))
        return (unit * (n // len(unit) + 2))[:max(n, len(unit) + rnd.randrange(600))]
    if kind == 4:
        # Codes of very different length: byte k is half as frequent as byte k - 1.
        return bytes(min(int(rnd.expovariate(0.69)), 255) for _ in range(n))
    if kind == 5:
        words = [bytes(rnd.choice(b"etaoinshrdlu") for _ in range(rnd.randrange(1, 9))) for _ in range(200)]
        return b" ".join(rnd.choice(words) for _ in range(n // 5))
    with open(rnd.choice(files), "rb") as f:
        d = f.read()
    at = rnd.randrange(len(d) + 1)
    return d[at:at + n]


def zlib_pack(rnd, fmt, data):
    c = zlib.compressobj(rnd.randrange(10), zlib.DEFLATED, BITS[fmt] if fmt != "deflate" else -rnd.randrange(9, 16), rnd.randrange(1, 10),
                         rnd.choice([zlib.Z_DEFAULT_STRATEGY, zlib.Z_FILTERED, zlib.Z_HUFFMAN_ONLY, zlib.Z_RLE, zlib.Z_FIXED]))
    out = b""
    at = 0
    while at < len(data):
        n = rnd.choice([1 << 20, rnd.randrange(1, 9000)])
        out += c.compress(data[at:at + n])
        at += n
        if rnd.random() < 0.3:
            out += c.flush(rnd.choice([zlib.Z_SYNC_FLUSH, zlib.Z_FULL_FLUSH]))
    return out + c.flush()


def wanted(fmt, data):
    """What zlib says of data: its answer in the form of the program's."""
    if fmt == "gzip":
        if not data:
            return "short"  # Python calls nothing at all an empty file
        if len(data) > 3 and data[3] & 0xE0:
            return "bad"  # RFC 1952 refuses flags it does not know; Python does not look
        try:
            return "ok " + gzip.decompress(data).hex()
        except EOFError:
            return "short"
        except (zlib.error, OSError):
            return "bad"
    d = zlib.decompressobj(BITS[fmt])
    try:
        out = d.decompress(data)
    except zlib.error:
        return "bad"
    if not d.eof:
        return "short"
    return "bad" if d.unused_data else "ok " + out.hex()


def main():
    a = lychdiff.parser(__doc__.split("\n")[0], 3000).parse_args()
    rnd = random.Random(a.seed)
    files = sources(rnd)
    rep = lychdiff.Report("std/compress")
    lines, checks = [], []

    def sizes():
        return ",".join(str(rnd.choice([1, 2, 7, 100, 4096, 70000])) for _ in range(rnd.randrange(1, 4)))

    def add(op, fmt, sz, data, kind, check):
        lines.append("%s %s %s %s" % (op, fmt, sz, data.hex()))
        checks.append((kind, check))

    for i in range(a.cases):
        fmt = rnd.choice(["gzip", "zlib", "deflate"])
        data = some_data(rnd, files)
        sz = sizes()
        if len(data) > 20000 and max(map(int, sz.split(","))) < 100:
            sz = "3000," + sz
        what = i % 4
        if what == 0:
            back = lambda got, d=data, f=fmt: (wanted(f, bytes.fromhex(got)), "ok " + d.hex())
            add(rnd.choice(["pack", "packs"]), fmt, sz, data, "packed by std/compress", back)
        elif what == 1:
            packed = zlib_pack(rnd, fmt, data)
            add(rnd.choice(["unpack", "unpacks"]), fmt, sz, packed, "packed by zlib", lambda got, d=data: (got, "ok " + d.hex()))
            add(rnd.choice(["unpack", "unpacks"]), fmt, sz, packed[:rnd.randrange(len(packed))], "cut short", lambda got: (got, "short"))
        else:
            if what == 2:
                b = bytearray(zlib_pack(rnd, fmt, data[:3000]))
                for _ in range(rnd.randrange(1, 4)):
                    at = rnd.randrange(len(b))
                    k = rnd.randrange(5)
                    if k == 0:
                        b[at] = rnd.randrange(256)
                    elif k == 1:
                        b[at] ^= 1 << rnd.randrange(8)
                    elif k == 2:
                        del b[at:at + rnd.randrange(1, 9)]
                    elif k == 3:
                        b[at:at] = bytes(rnd.getrandbits(8) for _ in range(rnd.randrange(1, 9)))
                    else:
                        del b[at:]
                    if not b:
                        break
                b = bytes(b)
            else:
                # Random bits after the start of a block with its own tables, or of any.
                fmt = "deflate"
                b = bytes(rnd.getrandbits(8) for _ in range(rnd.randrange(1, 300)))
                if rnd.random() < 0.8:
                    b = bytes([(b[0] & 0xF8) | rnd.choice([4, 5, 2, 3])]) + b[1:]
            want = wanted(fmt, b)
            add(rnd.choice(["unpack", "unpacks"]), fmt, sz, b, "damaged", lambda got, w=want: (got, w))
    out = lychdiff.run_lychee(a.lychee, "compress", PROGRAM, lines)
    states = {}
    for (kind, check), line, got in zip(checks, lines, out):
        g, w = check(got)
        if kind == "damaged":
            states[w.split(" ")[0]] = states.get(w.split(" ")[0], 0) + 1
            # Which of two faults is met first is not the same everywhere.
            if {g, w} == {"bad", "short"}:
                g = w
        rep.check(kind, line[:200], g[:200] + str(len(g)) if g != w else "", w[:200] + str(len(w)) if g != w else "")
    if len(out) != len(lines):
        rep.check("answers", "", len(out), len(lines))
    rep.note("damaged inputs: %s" % ", ".join("%d %s" % (n, k) for k, n in sorted(states.items())))
    rep.finish()


if __name__ == "__main__":
    main()
