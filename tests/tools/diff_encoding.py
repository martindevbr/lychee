"""Differential test of std/encoding against Python's binascii and base64.

    python tests/tools/diff_encoding.py [--seed N] [--cases N]

Encoders are compared byte for byte. Decoders are compared with a strict
reading written here (alphabet, length, padding only at the end, zero trailing
bits) and that reading is itself checked against binascii.a2b_base64 in strict
mode: whatever this reading accepts binascii must decode to the same bytes, and
the only texts binascii accepts and this reading rejects are those with
non-zero trailing bits, which std/encoding rejects on purpose so that every
byte string has a single text form.
"""
import base64
import binascii
import random
import re

import lychdiff

PROGRAM = r'''
import "std/fs"
import "std/encoding"
''' + lychdiff.HEX_HELPERS + r'''
fn show(r []byte) str {
	return "ok " + tohex(str(r))
}

fn main() ! {
	for line in split(read_file(args()[0])?, "\n") {
		p := split(line, " ")
		text := unhex(p[1])
		if p[0] == "e" {
			data := bytes(text)
			println("${hex_encode(data)} ${base64_encode(data)} ${base64url_encode(data)}")
		} else if p[0] == "h" {
			r := hex_decode(text) catch e {
				println("err")
				continue
			}
			println(show(r))
		} else if p[0] == "b" {
			r := base64_decode(text) catch e {
				println("err")
				continue
			}
			println(show(r))
		} else if p[0] == "u" {
			r := base64url_decode(text) catch e {
				println("err")
				continue
			}
			println(show(r))
		}
	}
}
'''

STD = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
URL = STD[:62] + "-_"


def ref_decode(text, alphabet, padded):
    """Strict base64: the bytes, or None."""
    body = text
    if padded:
        if len(text) % 4 != 0:
            return None
        if text.endswith("=="):
            body = text[:-2]
        elif text.endswith("="):
            body = text[:-1]
    if len(body) % 4 == 1:
        return None
    acc = 0
    for c in body:
        v = alphabet.find(c)
        if v < 0 or c == "":
            return None
        acc = acc << 6 | v
    extra = len(body) * 6 % 8
    if acc & ((1 << extra) - 1):
        return None
    return (acc >> extra).to_bytes(len(body) * 6 // 8, "big")


def py_strict(text):
    try:
        return binascii.a2b_base64(text.encode("latin-1"), strict_mode=True)
    except (binascii.Error, ValueError):
        return None


def trailing_bits_only(text):
    """True when the text is valid base64 except for non-zero trailing bits."""
    m = re.fullmatch(r"(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)", text)
    return m is not None


def line(r):
    return "err" if r is None else "ok " + r.hex()


def main():
    args = lychdiff.parser(__doc__.split("\n")[0], 20000).parse_args()
    rng = random.Random(args.seed)
    rep = lychdiff.Report("std/encoding")

    # Encoders: every length 0..70 many times, patterns, and some large inputs.
    datas = [bytes([b]) * n for n in range(0, 8) for b in (0, 255, 0x80, 0xfb, 0xff)]
    datas += [bytes(range(256)), bytes(range(255, -1, -1)), b"\xfb\xff\xbf" * 20, b"\xff\xef" * 21]
    per = max(1, args.cases // 71)
    for n in range(0, 71):
        datas += [rng.randbytes(n) for _ in range(per)]
    datas += [rng.randbytes(n) for n in (255, 256, 257, 1000, 4095, 4096, 4097, 65535, 65536, 65537, 100001, 300000)]
    want = []
    for d in datas:
        want.append("%s %s %s" % (binascii.hexlify(d).decode(), base64.b64encode(d).decode(), base64.urlsafe_b64encode(d).decode().rstrip("=")))
    got = lychdiff.run_lychee(args.lychee, "enc_encode", PROGRAM, ["e " + d.hex() for d in datas])
    lychdiff.compare(rep, "hex_encode, base64_encode, base64url_encode", [d[:40].hex() for d in datas], got, want)

    # Decoders on the texts the encoders make (round trips), upper-case hex included.
    lines = []
    want = []
    for d in datas:
        h = d.hex()
        for t in (h, h.upper(), "".join(rng.choice([c.upper(), c]) for c in h)):
            lines.append("h " + lychdiff.hx(t))
            want.append(line(d))
        lines.append("b " + lychdiff.hx(base64.b64encode(d)))
        want.append(line(d))
        lines.append("u " + lychdiff.hx(base64.urlsafe_b64encode(d).rstrip(b"=")))
        want.append(line(d))
    got = lychdiff.run_lychee(args.lychee, "enc_round", PROGRAM, lines)
    lychdiff.compare(rep, "decode of encoded text", [x[:80] for x in lines], got, want)

    # Malformed text.
    junk = "=+/-_ \t\r\n\x00.,:@[`{gG\x7f\x80\xff"
    texts_h = ["", "0", "00", "0g", "g0", "0x00", " 00", "00 ", "0 0", "00\n", "+1", "-1", "\xff\xff", "A", "aB", "ABCDEFabcdef0123456789", "abc"]
    texts_b = ["", "=", "==", "===", "====", "A", "AA", "AAA", "AAAA", "A===", "AA==", "AAA=", "AA=A", "A=AA", "=AAA", "AA=", "AAA", "AB==", "AAB=", "AQ==", "AR==", "AAE=", "AAF=", "////", "++++", "----", "____",
               "AA==AA==", "AAAA====", "AAAA=", "AAAA==", "AAAAA===", "AAAAAA==", "AAAAAAA=", " AAAA", "AAAA ", "AA AA", "AAAA\n", "AA\nAA", "AAAA\r\n", "AAA\x00", "\xff\xff\xff\xff", "AA.=", "AA=.", "A-_A", "AA-=",
               "QQ==", "QR==", "QUI=", "QUJ=", "QUJD", "Zm9v", "Zm9vYg==", "Zm9vYh==", "Zm9vYmE=", "Zm9vYmF="]
    texts_u = list(texts_b) + ["A", "AA", "AB", "AQ", "AAA", "AAB", "AAE", "A-", "A_", "-_-_", "A+", "A/", "AAAAA", "AAAAAA", "AAAAAAA", "Zm9vYg", "Zm9vYh", "Zm9vYmE", "Zm9vYmF"]
    n = args.cases
    for _ in range(n):
        d = rng.randbytes(rng.randint(0, 12))
        h = d.hex()
        s = base64.b64encode(d).decode()
        u = base64.urlsafe_b64encode(d).decode().rstrip("=")
        for kind, t, bucket in (("h", h, texts_h), ("b", s, texts_b), ("u", u, texts_u)):
            alpha = {"h": "0123456789abcdefABCDEFgG", "b": STD + "=", "u": URL + "="}[kind] + junk
            for _ in range(rng.randint(1, 2)):
                op = rng.randint(0, 4)
                i = rng.randint(0, len(t))
                if op == 0 and t:
                    i = min(i, len(t) - 1)
                    t = t[:i] + t[i + 1:]
                elif op == 1:
                    t = t[:i] + rng.choice(alpha) + t[i:]
                elif op == 2 and t:
                    i = min(i, len(t) - 1)
                    t = t[:i] + rng.choice(alpha) + t[i + 1:]
                elif op == 3:
                    t = t + rng.choice(["=", "==", "===", "A", " ", "\n"])
                elif op == 4:
                    t = t[:i]
            bucket.append(t)
    # Random text over the alphabet, so most of it is accepted when its trailing bits are zero.
    for _ in range(n):
        k = rng.randint(0, 9)
        texts_b.append("".join(rng.choice(STD) for _ in range(k)) + rng.choice(["", "", "=", "=="]))
        texts_u.append("".join(rng.choice(URL) for _ in range(k)))
        texts_h.append("".join(rng.choice("0123456789abcdefABCDEF") for _ in range(k)))

    def want_hex(t):
        try:
            return line(binascii.unhexlify(t.encode("latin-1")))
        except (binascii.Error, ValueError):
            return "err"

    got = lychdiff.run_lychee(args.lychee, "enc_hex", PROGRAM, ["h " + lychdiff.hx(t) for t in texts_h])
    lychdiff.compare(rep, "hex_decode", [repr(t) for t in texts_h], got, [want_hex(t) for t in texts_h])

    refs = [ref_decode(t, STD, True) for t in texts_b]
    stricter = 0
    for t, r in zip(texts_b, refs):
        py = py_strict(t)
        if r is not None:
            assert py == r, (t, r, py)
        elif py is not None:
            assert trailing_bits_only(t), "binascii strict mode accepts %r for another reason" % t
            stricter += 1
    got = lychdiff.run_lychee(args.lychee, "enc_b64", PROGRAM, ["b " + lychdiff.hx(t) for t in texts_b])
    lychdiff.compare(rep, "base64_decode", [repr(t) for t in texts_b], got, [line(r) for r in refs])
    rep.note("%d of %d base64 texts have non-zero trailing bits: binascii strict mode accepts them, base64_decode rejects them by design" % (stricter, len(texts_b)))

    refs = [ref_decode(t, URL, False) for t in texts_u]
    for t, r in zip(texts_u, refs):
        if r is not None:
            assert base64.urlsafe_b64decode(t + "=" * (-len(t) % 4)) == r, t
    got = lychdiff.run_lychee(args.lychee, "enc_b64url", PROGRAM, ["u " + lychdiff.hx(t) for t in texts_u])
    lychdiff.compare(rep, "base64url_decode", [repr(t) for t in texts_u], got, [line(r) for r in refs])
    rep.finish()


if __name__ == "__main__":
    main()
