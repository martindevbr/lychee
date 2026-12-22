# std/compress

gzip, zlib and deflate (RFC 1952, 1950, 1951), both ways.

```
gzip(data str) str                      gunzip(data str) !str
zlib_compress(data str) str             zlib_decompress(data str) !str
deflate(data str) str                   inflate(data str) !str              no header and no checksum
gunzip_max(data str, max int) !str      with another limit than 100 MB
gzip_file(from str, to str) !           gunzip_file(from str, to str, max int) !      files of any size
```

**What unpacks is limited.** A megabyte can unpack to a gigabyte, so the three functions that unpack fail with `the data unpacks to more than 104857600 bytes; allow more with a larger limit`. Files have no default: `gunzip_file` asks for the limit.

They fail also when the data is damaged, cut short, or followed by something that is not another gzip member, and when the checksum or the length does not match.

## In pieces

```
p := packer("gzip")                     or "zlib", "deflate"
out := pack(p, piece)                   what is ready so far, often ""
out += pack_end(p)

u := unpacker("gzip")
u.max = 1000000000                      the limit for everything that comes out
text := unpack(u, piece)?
unpack_end(u)?                          fails when the data is cut short
```

Memory does not grow with the length: packing a file of 312 MB and unpacking it again took 12 MB.

## Size and speed

Packing works as zlib's level 6 does: sizes are within 0.1% of zlib's on source code, documentation, a program and an image. Packing runs at about 70 to 90% of zlib's speed, unpacking at 0.8 to 1.4 times. `tests/tools/diff_compress.py` compares both directions with Python's `zlib` and `gzip` on random, real and damaged data.
