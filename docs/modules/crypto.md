# std/crypto

Hashes, message authentication, encryption, key exchange and signatures, written in Lychee. It is the cryptography under the https server, and under the https client on Linux. It has not been audited. X25519, ECDH, ECDSA and RSA signatures take the same steps and touch the same addresses for every key; see "Time and keys" below.

```
random_bytes(n int) []byte                       from the system: getrandom on Linux, BCryptGenRandom on Windows
sha384(data []byte) []byte                       48 bytes
sha512(data []byte) []byte                       64 bytes
hmac_sha256(key []byte, data []byte) []byte      also hmac_sha384, hmac_sha512
hkdf_extract(salt []byte, ikm []byte) []byte     HKDF with SHA-256 (RFC 5869)
hkdf_expand(prk []byte, info []byte, n int) []byte
chacha20(key []byte, nonce []byte, counter int, data []byte) []byte      32-byte key, 12-byte nonce
poly1305(key []byte, msg []byte) []byte          16-byte tag under a one-time key
chacha20_poly1305_seal(key, nonce, aad, plain []byte) []byte             ciphertext, then a 16-byte tag
chacha20_poly1305_open(key, nonce, aad, sealed []byte) ![]byte           fails when anything was changed
aes_gcm_seal(key, nonce, aad, plain []byte) []byte                       16- or 32-byte key, 12-byte nonce
aes_gcm_open(key, nonce, aad, sealed []byte) ![]byte
x25519(scalar []byte, point []byte) []byte       RFC 7748
x25519_base(scalar []byte) []byte                public value of a private scalar
ecdh(curve str, key []byte, point []byte) ![]byte    shared secret on "P-256" or "P-384"; fails when the point is not on the curve
rsa_verify(n []byte, e []byte, hash str, digest []byte, sig []byte) bool        PKCS #1 v1.5
rsa_pss_sign(key RsaKey, hash str, digest []byte) ![]byte                       a signature with a new salt
rsa_sign(key RsaKey, hash str, digest []byte) ![]byte                           a PKCS #1 v1.5 signature; rsa_verify checks it
rsa_key(key RsaKey) !RsaKey                      checks and prepares a key given as its numbers; pem_rsa_key of std/x509 does it
rsa_pss_verify(n []byte, e []byte, hash str, digest []byte, sig []byte) bool    PSS, MGF1, salt as long as the digest
ecdsa_verify(curve str, key []byte, digest []byte, sig []byte) bool             "P-256" or "P-384"
ecdsa_sign(curve str, key []byte, digest []byte) ![]byte     a DER signature; key is the private number, 32 or 48 bytes
ecdsa_public(curve str, key []byte) ![]byte      the public point of a private key
password_hash(password str) str                  scrypt, a random salt, the parameters in the text
password_check(password str, hash str) bool      false for a wrong password or a malformed hash
scrypt(password, salt []byte, n, r, p, klen int) []byte                  RFC 7914
pbkdf2_sha256(password, salt []byte, iter int, n int) []byte             RFC 8018 with HMAC-SHA256
same_bytes(a []byte, b []byte) bool              comparison in constant time
same_text(a str, b str) bool
```

**Passwords.** `password_hash` runs scrypt with N = 2^15, r = 8, p = 1 (32 MB of memory, about 0.2 s on a laptop) over a random 16-byte salt and returns text such as `$scrypt$ln=15,r=8,p=1$<salt>$<hash>`, the salt and the 32-byte hash in base64 without padding. Store that text; `password_check` reads the parameters back from it, so hashes made with other parameters keep working when the defaults change. It refuses hashes that ask for more than ln=20, r=32 or p=16, so a changed row in a database cannot make one check take minutes or gigabytes, and compares in constant time. scrypt was chosen over Argon2id because it needs only SHA-256 and Salsa20/8, both small, and it has official test vectors (RFC 7914), which tests/password.lych checks along with the PBKDF2 vectors of the same RFC. With 32 MB per check, a server that checks many logins at once needs that much memory for each.

The signature checks accept one form of each signature: an RSA signature is as long as the modulus (RFC 8017), and an ECDSA signature is exact DER. A key or a nonce of a wrong length stops the program with a message.

`hash` is `"sha256"`, `"sha384"` or `"sha512"` and `digest` is the hash of the signed message. RSA keys are the big-endian modulus and exponent; an ECDSA key is the uncompressed point (`04`, x, y) and the signature is DER. SHA-256 itself is in std/hash. `ecdsa_sign` takes its nonce from the key and the digest (RFC 6979), so it needs no random numbers and gives the same signature each time; `pem_private_key` of std/x509 reads a key from a file. `rsa_pss_sign` takes about 0.5 ms with 2048 bits; it checks each signature before it gives it away, so that a fault of the machine cannot reveal the key. `rsa_sign` makes the older PKCS #1 v1.5 signatures, for protocols such as DKIM that ask for them, with the same check.

**Time and keys.** `ecdsa_sign`, `ecdsa_public`, `ecdh`, `x25519`, HMAC, HKDF, ChaCha20-Poly1305 and AES-GCM have no branch and no memory address that depends on the key or the nonce. [tests/tools/ct_trace.py](../../tests/tools/ct_trace.py) checks it on Linux, once a week in CI or by hand because it takes minutes: it runs each operation one instruction at a time with keys such as 1, the largest one and random ones, and compares every instruction address and every memory address. A P-256 signature is the same 767,091 addresses for each. This covers neither power or electromagnetic measurements, nor faults, nor what the processor does by speculation, and copies of keys in freed memory are only partly erased. [tests/tools/constant_time.lych](../../tests/tools/constant_time.lych) checks the same functions, as Lychee code, by following secrets through the interpreter.

Speed, on 16 KB messages (see [Measurements](../measurements/crypto.md)): ChaCha20-Poly1305 up to 3,300 MB/s, AES-128-GCM up to 7,900 MB/s (3,200 without VAES) and SHA-256 about 2,000 MB/s on a processor with the AES, SHA and AVX2 instructions. Without them they run at about 150, 38 and 120 MB/s. No branch or address in the ciphers and hashes depends on a key or a message, with those instructions or without them ([SECURITY-REVIEW.md](../SECURITY-REVIEW.md#constant-time)). SHA-384 and SHA-512 run at about 670 MB/s. One X25519 product takes about 0.03 ms, an ECDSA check 0.05 ms on P-256 and 0.26 ms on P-384, and an RSA 2048 check 0.012 ms, on a processor with `mulx`, `adcx` and `adox`; without them an X25519 product and an RSA check take about 0.045 ms, a P-256 check 0.08. The first ECDSA check on a curve in each thread also makes a table that is kept (3 to 4 KB). The signature checks take a time that depends on the numbers, which are public. A P-256 signature takes about 0.025 ms and an ECDH product on it 0.12 ms; the first one in a program also makes a table of 64 KB in 1 ms.
