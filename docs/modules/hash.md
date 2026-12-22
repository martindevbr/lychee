# std/hash

```
sha256(data []byte) []byte              the 32-byte digest
sha256_hex(s str) str                   digest of the text as 64 hex characters
fnv1a(s str) int                        32-bit FNV-1a of the text bytes, from 0 to 4294967295
```

`tests/tools/diff_crypto.py` compares these and the functions of std/crypto with Python's `hashlib` and with Python integers, on every length around the block boundaries.
