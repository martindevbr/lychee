"""Handshakes with random damage, against the TLS client of std/http.

    python3 tests/tools/fuzz_tls.py [--seed N] [--cases N] [--native] [path to lychee]

Each case is a server of minitls.py that changes one or more of its messages, certificates or
records before they are encrypted, so that the damage reaches the code behind the encryption.
The client may refuse the connection. It may not stop, touch memory that is not its own (it
runs in the interpreter with every access checked, unless --native), or hang; and it may give
the answer only when the damage changed nothing that it has to check. Linux only (or WSL).
"""

import argparse
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from minitls import *  # noqa: E402,F403
import tls_rules  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def damage(rnd, b):
    b = bytearray(b)
    for _ in range(rnd.choice([1, 1, 1, 2, 4])):
        n = len(b)
        at = rnd.randrange(n + 1)
        k = rnd.randrange(7)
        if k == 0 and at < n:
            b[at] = rnd.randrange(256)
        elif k == 1 and at < n:
            b[at] ^= 1 << rnd.randrange(8)
        elif k == 2:
            del b[at:at + rnd.randrange(1, 20)]
        elif k == 3:
            b[at:at] = rnd.randbytes(rnd.randrange(1, 20))
        elif k == 4 and at < n:
            b[at] = rnd.choice([0, 1, 0x7F, 0x80, 0xFF])
        elif k == 5:
            b[at:at] = b[at:at + rnd.randrange(1, 60)]
        elif rnd.randrange(4) == 0:
            del b[at:]
    return bytes(b)


def case(rnd, i):
    """The chain, and what the server does otherwise."""
    chain = [tls_rules.leaf()] if rnd.randrange(2) else tls_rules.under(tls_rules.CA)
    # After a message cut short both sides wait for the other: not for long.
    how = {"timeout": 6}
    kind = rnd.randrange(10)

    def edit(s, m):
        body = damage(rnd, m[4:])
        # With a right length the damage goes further.
        return message(m[0], body) if rnd.randrange(4) else damage(rnd, m)
    if kind == 0:
        j = rnd.randrange(len(chain))
        chain[j] = damage(rnd, chain[j])
    elif kind == 1:
        # A certificate that is damaged, and then signed as it should be.
        good = tls_rules.GOOD[:]
        good[rnd.randrange(4)] = damage(rnd, good[rnd.randrange(4)])
        chain[0] = tls_rules.leaf(good, issuer=tls_rules.ROOT_NAME if len(chain) == 1 else tls_rules.MID_NAME, signer=tls_rules.ROOT_KEY if len(chain) == 1 else tls_rules.MID_KEY)
    elif kind == 2:
        for what in rnd.sample(["ee", "cert", "cv", "fin"], rnd.randrange(1, 3)):
            how["edit_" + what] = edit
    elif kind == 3:
        how["order"] = [rnd.choice(["ee", "request", "cert", "cv", "fin"]) for _ in range(rnd.randrange(1, 8))]
    elif kind == 4:
        how["hello_records"] = lambda s: damage(rnd, record(22, s.server_hello())) if rnd.randrange(3) == 0 else record(22, edit(s, s.server_hello()))
    elif kind == 5:
        # Key exchange on P-256, asked for by a request that may be damaged.
        cookie = rnd.randbytes(rnd.randrange(1, 300))
        how["retry"] = RETRY_P256 + rnd.choice([[], [extension(44, len(cookie).to_bytes(2, "big") + cookie)]])
        what = rnd.randrange(4)
        if what < 2:
            how["edit_retry"] = edit
        elif what == 2:
            how["share"] = lambda s: damage(rnd, s.pub)
        else:
            how["edit_cv"] = edit
    elif kind > 6:
        # A server of TLS 1.2: damage in the clear, behind change_cipher_spec, and in the order.
        how["old"] = True
        what = rnd.randrange(4)
        names = ["hello", "cert", "key", "request", "done"]
        if rnd.randrange(3) == 0:
            how["order"] = names[1:]
        if rnd.randrange(3) == 0:
            how["group"] = 0x17
        if what == 0:
            for name in rnd.sample(names, rnd.randrange(1, 3)):
                how["edit_" + name] = edit
        elif what == 1:
            how["order"] = [rnd.choice(["cert", "key", "request", "done", "ticket", "status"]) for _ in range(rnd.randrange(1, 7))]
        elif what == 2:
            how["flight"] = lambda s, ms: s.sock.sendall(damage(rnd, b"".join(record(22, m) for m in ms)))
        else:
            which = rnd.choice(["change", "last", "app"])
            if which == "change":
                how["change"] = damage(rnd, record(20, b"\x01"))
            elif which == "last":
                how["last"] = lambda s: s.writer.seal(rnd.choice([20, 21, 22, 22, 22, 23]), damage(rnd, message(20, bytes(12))))
            else:
                how["app"] = lambda s: [s.sock.sendall(damage(rnd, s.writer.seal(rnd.choice([21, 22, 23]), answer("hello")))) for _ in range(3)]
    else:
        def app(s):
            for _ in range(rnd.randrange(1, 6)):
                k = rnd.choice([21, 22, 22, 23, 23])
                s.send(k, damage(rnd, rnd.choice([tls_rules.TICKET, message(24, b"\x00"), answer("hello"), b"\x01\x00"])))
        how["app"] = app
    return ("case %d" % i, lambda: chain, None, how)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--cases", type=int, default=200)
    ap.add_argument("--native", action="store_true")
    ap.add_argument("lychee", nargs="?", default=os.path.join(ROOT, "target", "release", "lychee"))
    a = ap.parse_args()
    if not sys.platform.startswith("linux"):
        sys.exit("fuzz_tls.py runs on Linux (or in WSL)")
    failed = 0
    refused = 0
    for start in range(a.first, a.first + a.cases, 50):
        batch = []
        for i in range(start, min(start + 50, a.first + a.cases)):
            n, chain, _, how = case(random.Random(a.seed * 1000003 + i), i)
            batch.append((n, chain(), tls_rules.LEAF_KEY, how, "localhost", "", None))
        lines, code, err = tls_rules.run_client(batch, os.path.abspath(a.lychee), not a.native)[:3]
        refused += sum(1 for x in lines if x.startswith("error"))
        odd = [x for x in lines if not x.startswith("error ") and not x[:3].isdigit()]
        if code != 0 or len(lines) != len(batch) or odd:
            failed += 1
            print("FAIL the client ended with %s in case %d (seed %d)\n%s%s" % (code, start + len(lines), a.seed, "\n".join(odd), err[-3000:]))
    print("tls fuzz: %d cases, %d refused, %d failed" % (a.cases, refused, failed))
    sys.exit(failed > 0)


if __name__ == "__main__":
    main()
