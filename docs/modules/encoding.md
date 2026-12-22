# std/encoding

```
hex_encode(data []byte) str             lower-case, two characters per byte
hex_decode(s str) ![]byte               accepts either case; odd length or other characters fail
base64_encode(data []byte) str          standard alphabet with = padding
base64_decode(s str) ![]byte            fails on bad length, bad characters, misplaced padding or non-zero trailing bits
base64url_encode(data []byte) str       alphabet with - and _, no padding
base64url_decode(s str) ![]byte         fails on =, the standard + and / characters, bad length or non-zero trailing bits
```

The decoders are strict: no whitespace, no padding in the middle, and the bits left over in the last character must be zero, so each byte string has exactly one text. Python's `binascii.a2b_base64` in strict mode accepts the same texts except for that last rule. `tests/tools/diff_encoding.py` compares all six functions with Python on every length from 0 to 70 and on damaged texts.
