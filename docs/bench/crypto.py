# The same measurements as crypto.lych with OpenSSL, through the Python package
# `cryptography`, and with hashlib (also OpenSSL). python docs/bench/crypto.py
import hashlib, os, time
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305, AESGCM
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives import hashes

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
