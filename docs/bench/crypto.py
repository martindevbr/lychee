"""The same measurements as crypto.lych with OpenSSL, through the Python package `cryptography`,
and with hashlib (also OpenSSL).

    python docs/bench/crypto.py                                    OpenSSL alone
    python docs/bench/crypto.py --turns [--rounds 10] [NAME=LYCHEE ...]

With --turns: public keys and SHA-512, each compiler given (target/release/lychee, without any)
in turns with `cryptography` and with `openssl speed`, all held to one processor, another one
every round. Prints microseconds, the median of all turns, and how many times those of
`openssl speed` the first compiler takes. `openssl speed` sets the key up once and calls the
operation in a loop; for `cryptography` the call from Python counts too, 1 to 5 us.
"""
import hashlib, os, re, statistics, subprocess, sys, tempfile, time
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305, AESGCM
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives import hashes

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EXE = ".exe" if os.name == "nt" else ""


def pin(cpu):
    """Holds this process, and those it starts, to a processor."""
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = k.OpenProcess.restype = ctypes.c_void_p
        k.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
        if not k.SetProcessAffinityMask(k.GetCurrentProcess(), 1 << cpu):
            raise OSError("cannot hold the process to processor %d" % cpu)
    else:
        os.sched_setaffinity(0, {cpu})


def jobs():
    """name, arguments for crypto.lych, the call of `cryptography`, `openssl speed`'s algorithm and column."""
    from cryptography.hazmat.primitives.asymmetric.utils import Prehashed
    def raw(n):
        return n.to_bytes((n.bit_length() + 7) // 8, "big").hex()
    out = []
    d = hashlib.sha256(b"a message").digest()
    pre = Prehashed(hashes.SHA256())
    for bits in (2048, 3072, 4096):
        k = rsa.generate_private_key(65537, bits)
        v, pub = k.private_numbers(), k.public_key()
        n = raw(v.public_numbers.n)
        s = k.sign(d, padding.PKCS1v15(), pre)
        out.append(("RSA %d check" % bits, ["rsa", "", n, "010001", d.hex(), s.hex()], lambda pub=pub, s=s: pub.verify(s, d, padding.PKCS1v15(), pre), "rsa%d" % bits, "verify"))
        if bits == 2048:
            pss = padding.PSS(padding.MGF1(hashes.SHA256()), 32)
            s2 = k.sign(d, pss, pre)
            out.append(("RSA 2048 check, PSS", ["pss", "", n, "010001", d.hex(), s2.hex()], lambda pub=pub: pub.verify(s2, d, pss, pre), "rsa2048", "verify"))
            half = lambda x: x.to_bytes(bits // 16, "big").hex()
            out.append(("RSA 2048 signature", ["rsa-sign", "", n, "010001"] + [half(x) for x in (v.p, v.q, v.dmp1, v.dmq1, v.iqmp)] + [d.hex()], lambda k=k: k.sign(d, pss, pre), "rsa2048", "sign"))
    for name, curve, h in (("256", ec.SECP256R1(), hashes.SHA256()), ("384", ec.SECP384R1(), hashes.SHA384())):
        k = ec.generate_private_key(curve)
        pub = k.public_key().public_numbers()
        size = int(name) // 8
        dg = hashlib.new("sha" + name, b"a message").digest()
        alg = ec.ECDSA(Prehashed(h))
        s = k.sign(dg, alg)
        point = "04" + pub.x.to_bytes(size, "big").hex() + pub.y.to_bytes(size, "big").hex()
        out.append(("P-%s check" % name, ["verify", name, point, dg.hex(), s.hex()], lambda k=k.public_key(), s=s, dg=dg, alg=alg: k.verify(s, dg, alg), "ecdsap" + name, "verify"))
        out.append(("P-%s signature" % name, ["sign", name, k.private_numbers().private_value.to_bytes(size, "big").hex(), dg.hex()], lambda k=k, dg=dg, alg=alg: k.sign(dg, alg), "ecdsap" + name, "sign"))
    k = X25519PrivateKey.generate()
    peer = X25519PrivateKey.generate().public_key()
    out.append(("X25519 product", ["x25519", "", k.private_bytes_raw().hex(), peer.public_bytes_raw().hex()], lambda: k.exchange(peer), "ecdhx25519", "op"))
    out.append(("X25519 new key", ["x25519-base", "", k.private_bytes_raw().hex()], X25519PrivateKey.generate, None, None))
    big = bytes(16384)
    out.append(("SHA-512 of 16 KB", ["sha512", ""], lambda: hashlib.sha512(big).digest(), "sha512", 16384))
    out.append(("SHA-384 of 1,000 bytes", ["sha384", "", (b"x" * 1000).hex()], lambda: hashlib.sha384(big[:1000]).digest(), "sha384", 1000))
    return out


def speed(alg, column):
    """Microseconds of one operation by `openssl speed`, in processor time."""
    if isinstance(column, int):
        text = subprocess.run(["openssl", "speed", "-elapsed", "-seconds", "1", "-bytes", str(column), "-mr", "-evp", alg], capture_output=True, text=True).stdout
        return column / float(re.search(r"^\+F:.*:([\d.]+)$", text, re.M).group(1)) * 1e6
    text = subprocess.run(["openssl", "speed", "-elapsed", "-seconds", "1", "-mr", alg], capture_output=True, text=True).stdout
    # +F2 is RSA and +F4 ECDSA: time of a signature, time of a check; +F5 is ECDH: operations per second.
    kind, _, _, *rest = re.search(r"^\+(F[245]:.*)$", text, re.M).group(1).split(":")
    # The number itself, or its inverse, by version: a time is below one second.
    x = [float(v) for v in rest]
    v = x[{"sign": 0, "verify": 1, "op": 0}[column]]
    return (v if v < 1 else 1 / v) * 1e6


def turns(rounds, given):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        programs = {}
        for spec in given or ["lychee=" + os.path.join(ROOT, "target", "release", "lychee" + EXE)]:
            name, path = spec.split("=", 1)
            programs[name] = os.path.join(tmp, name + EXE)
            subprocess.run([os.path.abspath(path), "build", os.path.join(ROOT, "docs", "bench", "crypto.lych"), "-o", programs[name]], check=True, stdout=subprocess.DEVNULL)
        columns = list(programs) + ["cryptography", "openssl speed"]
        print("%-24s" % "" + "".join("%15s" % c for c in columns) + "    ratio", flush=True)
        for title, args, call, alg, column in jobs():
            got = {c: [] for c in columns}
            for r in range(rounds):
                pin(2 * r % os.cpu_count())
                for name, exe in programs.items():
                    got[name] += [int(x) / 1000 for x in subprocess.run([exe] + args, capture_output=True, text=True, check=True).stdout.split()]
                for _ in range(8):
                    n, t = 0, time.perf_counter()
                    while time.perf_counter() - t < 0.025:
                        for _ in range(8):
                            call()
                        n += 8
                    got["cryptography"].append((time.perf_counter() - t) / n * 1e6)
                if alg and r % 2 == 0:
                    got["openssl speed"].append(speed(alg, column))
            v = {c: statistics.median(x) if x else None for c, x in got.items()}
            base = v["openssl speed"] or v["cryptography"]
            print("%-24s" % title + "".join("%15s" % ("%.2f" % v[c] if v[c] else "-") for c in columns) + "%9.2f" % (v[columns[0]] / base), flush=True)


if "--turns" in sys.argv:
    rest = sys.argv[1:]
    rest.remove("--turns")
    rounds = 10
    if "--rounds" in rest:
        rounds = int(rest.pop(rest.index("--rounds") + 1))
        rest.remove("--rounds")
    turns(rounds, rest)
    sys.exit()

msg = os.urandom(16384)
key = os.urandom(32)
nonce = os.urandom(12)
aad = os.urandom(13)
rounds = 640

def rate(name, n, secs):
    print(f"{name}: {n / 1048576 / secs:.1f} MB/s")

for name, f in [("chacha20-poly1305", lambda: ChaCha20Poly1305(key).encrypt(nonce, msg, aad)),
                ("aes-128-gcm", lambda: AESGCM(key[:16]).encrypt(nonce, msg, aad)),
                ("sha256", lambda: hashlib.sha256(msg).digest()),
                ("sha384", lambda: hashlib.sha384(msg).digest())]:
    t = time.perf_counter()
    for i in range(rounds):
        f()
    rate(name, rounds * 16384, time.perf_counter() - t)

def each(name, f, n=2000):
    t = time.perf_counter()
    for i in range(n):
        f()
    print(f"{name}: {(time.perf_counter() - t) / n * 1e6:.1f} us")

# One scalar multiplication each, as in crypto.lych; the keys are made before.
priv = X25519PrivateKey.generate()
peer = X25519PrivateKey.generate().public_key()
each("x25519", lambda: priv.exchange(peer))
for name, curve, h in (("p-256", ec.SECP256R1(), hashes.SHA256()), ("p-384", ec.SECP384R1(), hashes.SHA384())):
    k = ec.generate_private_key(curve)
    sig = k.sign(msg[:34], ec.ECDSA(h))
    pub = k.public_key()
    each(f"ecdsa {name} check", lambda: pub.verify(sig, msg[:34], ec.ECDSA(h)))
k = rsa.generate_private_key(65537, 2048)
sig = k.sign(msg[:34], padding.PKCS1v15(), hashes.SHA256())
pub = k.public_key()
each("rsa 2048 check", lambda: pub.verify(sig, msg[:34], padding.PKCS1v15(), hashes.SHA256()))
