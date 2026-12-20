# The same measurements as crypto.lych with OpenSSL, through the Python package
# `cryptography`, and with hashlib (also OpenSSL). python docs/bench/crypto.py
import hashlib, os, time
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305, AESGCM
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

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
t = time.perf_counter()
for i in range(50):
    X25519PrivateKey.generate().public_key()
print(f"x25519: {(time.perf_counter() - t) / 50 * 1000:.2f} ms")
