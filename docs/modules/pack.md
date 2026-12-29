# std/pack

Numbers as the bytes that a graphics card, a sound device or a file wants. `import "std/pack"`

```
pack_f32(out []byte, at int, xs []float, from, to int)   xs[from..to] as 32-bit floats, 4 bytes each, from byte `at` of out on
pack_i32(out []byte, at int, xs []int, from, to int)     as 32-bit whole numbers, from -2147483648 to 4294967295
pack_u16(out []byte, at int, xs []int, from, to int)     as 16-bit whole numbers, from 0 to 65535, 2 bytes each
```

They write into a list that is there already, so one list serves every picture of a game:

```lychee
import "std/pack"

fn main() {
	places := make([]float, 16 * 1000, 1)
	ids := [7, 8, 9]
	buf := make([]byte, 4 * len(places) + 4 * len(ids))
	pack_f32(buf, 0, places, 0, len(places))
	pack_i32(buf, 4 * len(places), ids, 0, len(ids))
	println(len(buf), buf[..4])
}
```

- The lowest byte comes first, as WebGPU, sound devices and most files want it.
- A float is rounded to the nearest one of 32 bits, of two that are as near to the even one. What is larger than the largest becomes infinity, and what is smaller than the smallest zero.
- A whole number that does not fit stops the program and the message names it. So does a range outside of the list, or one that has no room in `out`.
- `at` can be any byte. WebGPU itself wants places and sizes that 4 divides.
- To hand `out` to JavaScript without a copy, declare a function with `extern` that takes a `ptr` and give it the list: [WASM.md](../WASM.md).

There are no lists of 32-bit floats: `[]f32` is an error (E001) that names `pack_f32`. Until 0.48.0 it was taken as `[]float`, with 8 bytes a number.

To read and write one number of 32 bits at a time, without a pass over the whole list, a `[]byte` of 4 bytes a number does as a list of 32-bit floats or ints:

```
f32_at(b []byte, i int) float     number i, bytes 4*i..4*i+4
f32_set(b []byte, i int, x float) rounded to the nearest 32-bit float
i32_at(b []byte, i int) int       with a sign
i32_set(b []byte, i int, v int)   stops the program below -2147483648 or above 2147483647
```

```lychee
import "std/pack"

fn main() {
	heights := make([]byte, 4 * 1000000)       // a million floats of 32 bits, in half the memory of a []float
	for i in 0..1000000 { f32_set(heights, i, float(i) * 0.5) }
	total := 0.0
	for i in 0..1000000 { total += f32_at(heights, i) }
	println(total)
}
```

One number at a time costs about what it costs in a `[]float` or `[]int`: a look at the length, a load or a store, and for a float the conversion of the processor. Where memory is what a program waits for, half of it is half the time: ten lists of 344,064 numbers, each moved by one place with `xs[1..] = xs[..n]`, take 2.4 ms with 64 bits a number and 1.3 with 32 (WebAssembly 2.6 and 1.3; best of 15 on a busy Ryzen 5 5600GT). Loops over such numbers do not become vectors yet.

`pack_f32` is machine code on x86-64 (SSE2) and ARM64 and a short loop of `f32.demote_f64` as WebAssembly. 100,000 matrices of 16 floats, 12.8 MB, in ms (Ryzen 5 5600GT, Windows 11, node 24, best of 15):

| | Native | WebAssembly |
|---|---|---|
| `pack_f32` | 1.0 | 1.0 |
| the bits made by hand in Lychee, for ordinary numbers only | 2.7 | 2.7 |
| the same floats copied to another `[]float` | 1.3 | 1.8 |
| `pack_i32`, 1,600,000 numbers | 1.6 | 2.5 |
| `pack_u16`, 1,600,000 numbers | 0.7 | 1.5 |

Single numbers in both orders of bytes are in std/net_bytes: `put_u32_le(buf, v)`, `get_u32_le(buf, at)`.
