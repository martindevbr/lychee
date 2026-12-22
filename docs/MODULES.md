# Standard library modules

Modules beyond the core. Each is written in Lychee, has no `extern` declarations and works on any operating system (std/crypto asks the system only for random bytes). Import one with `import "std/name"`. `lychee summary std/name` prints its signatures. Names starting with `__` inside a module are internal.

## std/math

Float functions and whole-number helpers. Angles are in radians. `sqrt`, `floor`, `ceil`, `round`, `min`, `max` and `abs` are in the core.

```
PI   E                              3.141592653589793 and 2.718281828459045 (constants)
pow(x float, y float) float         x to the power y; pow(x, 0.0) is 1; a negative x needs a whole y, else nan
exp(x float) float                  e to the power x          expm1(x) is exp(x) - 1, accurate near 0
ln(x float) float                   natural logarithm; 0 gives -inf, a negative number gives nan
log2(x float) float                 log10(x float) float      exact for powers of two and of ten
sin(x) cos(x) tan(x)                any size of x: 1e22 is reduced as exactly as 1.0
asin(x) acos(x)                     nan outside -1..1
atan(x float) float                 in (-pi/2, pi/2)
atan2(y float, x float) float       angle of the point (x, y), in [-pi, pi]; y comes first
sinh(x) cosh(x) tanh(x)
hypot(x float, y float) float       sqrt(x*x + y*y) without overflow in the middle
cbrt(x float) float                 cube root, also of negative numbers
is_nan(x float) bool                is_inf(x float) bool
float_bits(x float) int             the 64 bits of the float; float_from_bits(b int) float is the inverse

gcd(a int, b int) int               greatest common divisor, never negative; gcd(0, 0) is 0
lcm(a int, b int) int               least common multiple, never negative
mod(a int, m int) int               remainder with the sign of m: mod(-7, 3) is 2 (-7 % 3 is -1)
ipow(base int, exp int) int         whole power; stops the program on overflow like `*`
isqrt(n int) int                    largest r with r*r <= n; 0 for a negative n
mul_mod(a int, b int, m int) int    (a * b) mod m without overflow, for any ints and m > 0
pow_mod(base int, exp int, m int) int   (base ^ exp) mod m, for exp >= 0 and m > 0
is_prime(n int) bool                exact for every int
choose(n int, k int) int            ways to choose k out of n; stops on overflow
clamp(x T, lo T, hi T) T            x limited to lo..hi, ints or floats
```

**Accuracy.** The float functions follow the methods of FreeBSD's msun (fdlibm). `tests/tools/math_accuracy.py` runs each one on 50,000 random inputs over its whole domain, and on edge inputs, and compares the bits with mpmath:

| Function | Largest error, in units of the last place |
|---|---|
| `sqrt` | 0.50 (correctly rounded) |
| `exp` `expm1` `ln` `log2` `log10` `pow` | 0.82 0.79 0.73 0.62 0.55 0.81 |
| `sin` `cos` `tan` | 0.74 0.75 0.78, including arguments up to 1.8e308 |
| `asin` `acos` `atan` `atan2` | 0.78 0.87 0.74 1.28 |
| `sinh` `cosh` `tanh` | 1.62 1.22 1.95 |
| `hypot` `cbrt` | 0.96 0.66 |

An error of 0.5 is the best possible; below 1.0 the result is one of the two floats around the exact value. Zeros keep their sign (`sin(-0.0)` is `-0.0`), an overflow gives `inf`, a domain error gives `nan`, and `nan` goes through every function except `pow(nan, 0.0)` and `pow(1.0, nan)`, which are 1 as in C and Python.

**Speed.** A call takes about 30 to 60 ns for `exp`, `ln`, `sin`, `cos` and `atan`, and about 150 ns for `pow` (`docs/bench/math_bench.lych`, pinned to one core). That is several times the cost in C: the compiler still moves floats through general registers.

`is_prime` is the Miller-Rabin test with the twelve bases that decide every number below 2^64. For numbers above about 3e9, `mul_mod` works by doubling, 63 steps a product, so one `is_prime` of a large number costs tens of microseconds.

## std/time

```
struct Date { year int, month int, day int, hour int, minute int, second int, weekday int }
```

`weekday` is 0 for Sunday up to 6 for Saturday. All times are UTC in the proleptic Gregorian calendar.

```
unix_ms() int                           milliseconds since 1970 now; unix_time() of the core gives seconds
date_from_unix(t int) Date              seconds since 1970-01-01; negative values work
date_to_unix(d Date) int                ignores weekday; fields out of range carry over
date_iso(d Date) str                    2026-12-18T20:43:56Z
date_parse_iso(s str) !Date             2026-12-18, 2026-12-18T20:43:56 or with a final Z; a space may replace T; fields are checked
weekday_name(weekday int) str           "Sunday" to "Saturday", "" when out of range
month_name(month int) str               "January" to "December", "" when out of range
days_in_month(year int, month int) int  0 when month is not 1..12
is_leap_year(year int) bool
```

Every int is a valid time: `date_from_unix` works from the lowest int (year -292277022657) to the highest (year 292277026596), and `date_to_unix` gives the same number back. Years before 1 are counted the astronomical way, so year 0 is the year before year 1 and is a leap year. `date_iso` writes years with at least four digits, `-0001` for a negative year and five or more digits after 9999; `date_parse_iso` reads only the four-digit forms above, year `0000` included. In `date_to_unix` a month outside 1..12 moves the year, and a day, hour, minute or second outside its range, negative ones included, moves the date by that much. When the moment does not fit in 64 bits, or the time of day alone does not, the program stops with an integer overflow; it never returns a wrapped number.

`tests/tools/diff_time.py` compares all of this with Python's `datetime` on random and edge inputs.

## std/encoding

```
hex_encode(data []byte) str             lower-case, two characters per byte
hex_decode(s str) ![]byte               accepts either case; odd length or other characters fail
base64_encode(data []byte) str          standard alphabet with = padding
base64_decode(s str) ![]byte            fails on bad length, bad characters, misplaced padding or non-zero trailing bits
base64url_encode(data []byte) str       alphabet with - and _, no padding
base64url_decode(s str) ![]byte         fails on =, the standard + and / characters, bad length or non-zero trailing bits
```

The decoders are strict: no whitespace, no padding in the middle, and the bits left over in the last character must be zero, so each byte string has exactly one text. Python's `binascii.a2b_base64` in strict mode accepts the same texts except for that last rule. `tests/tools/diff_encoding.py` compares all six functions with Python on every length from 0 to 70 and on damaged texts.

## std/hash

```
sha256(data []byte) []byte              the 32-byte digest
sha256_hex(s str) str                   digest of the text as 64 hex characters
fnv1a(s str) int                        32-bit FNV-1a of the text bytes, from 0 to 4294967295
```

`tests/tools/diff_crypto.py` compares these and the functions of std/crypto with Python's `hashlib` and with Python integers, on every length around the block boundaries.

## std/crypto

Hashes, message authentication, encryption, key exchange and signatures, written in Lychee. It is the cryptography under the https server, and under the https client on Linux. It has not been audited. X25519 and ECDSA signatures take the same steps and touch the same addresses for every key; see "Time and keys" below.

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
rsa_verify(n []byte, e []byte, hash str, digest []byte, sig []byte) bool        PKCS #1 v1.5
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

`hash` is `"sha256"`, `"sha384"` or `"sha512"` and `digest` is the hash of the signed message. RSA keys are the big-endian modulus and exponent; an ECDSA key is the uncompressed point (`04`, x, y) and the signature is DER. SHA-256 itself is in std/hash. `ecdsa_sign` takes its nonce from the key and the digest (RFC 6979), so it needs no random numbers and gives the same signature each time; `pem_private_key` of std/x509 reads a key from a file. There are no RSA signatures.

**Time and keys.** `ecdsa_sign`, `ecdsa_public`, `x25519`, HMAC, HKDF, ChaCha20-Poly1305 and AES-GCM have no branch and no memory address that depends on the key or the nonce. [tests/tools/ct_trace.py](../tests/tools/ct_trace.py) checks it on Linux, once a week in CI or by hand because it takes minutes: it runs each operation one instruction at a time with keys such as 1, the largest one and random ones, and compares every instruction address and every memory address. A P-256 signature is the same 767,091 addresses for each. This covers neither power or electromagnetic measurements, nor faults, nor what the processor does by speculation, and copies of keys in freed memory are only partly erased. [tests/tools/constant_time.py](../tests/tools/constant_time.py) checks the same functions, as Lychee code, by following secrets through the interpreter.

Speed, on 16 KB messages (see [Measurements](MEASUREMENTS.md#https-and-cryptography)): ChaCha20-Poly1305 about 1,950 MB/s, AES-128-GCM about 3,200 MB/s and SHA-256 about 2,000 MB/s on a processor with the AES, SHA and AVX2 instructions. Without them they run at about 150, 38 and 120 MB/s. No branch or address in the ciphers and hashes depends on a key or a message, with those instructions or without them ([SECURITY-REVIEW.md](SECURITY-REVIEW.md#constant-time)). SHA-384 and SHA-512 run at about 670 MB/s. One X25519 product takes about 0.05 ms, an ECDSA check 0.09 ms on P-256 and 0.29 ms on P-384, and an RSA 2048 check 0.06 ms; these need no special instructions. The first ECDSA check on a curve in each thread also makes a table that is kept (3 to 4 KB). The signature checks take a time that depends on the numbers, which are public. A P-256 signature takes about 0.04 ms; the first one in a program also makes a table of 64 KB in 1 ms.

## std/x509

Certificates in DER form and private keys, for the TLS client of Linux and the https server.

```
struct X509Cert { der, tbs, sig_alg, sig, issuer, subject, not_before, not_after, key_alg, key, key_e, is_ca, path_len, dns, ips, server_ok, sign_ok, ... }
x509_parse(der []byte) !X509Cert
x509_signed_by(c X509Cert, issuer X509Cert) bool
x509_host_ok(c X509Cert, host str) bool          DNS names with a leading `*.` for one label, IPv4 addresses
x509_verify(chain []X509Cert, roots []X509Cert, host str, now int) !
pem_certificates(text str) [][]byte              the DER of each CERTIFICATE block
pem_private_key(text str) !EcKey                 .curve and .key of a P-256 or P-384 key, PKCS #8 or SEC 1, for ecdsa_sign
```

`x509_verify` takes the chain as a server sends it, its own certificate first, and fails with the reason: wrong host, expired, not meant for a server, not from a trusted authority. It follows RFC 5280: every signature, the validity dates, the CA flag, path length, key usage and extended key usage, name constraints, critical extensions and key sizes. It does not check revocation or certificate policies, and it does not fetch missing intermediates. [SECURITY-REVIEW.md](SECURITY-REVIEW.md#certificates-rfc-5280-and-rfc-6125) lists each rule.

## std/tls13

The TLS 1.3 server behind `http_tls` ([HTTPS server](REFERENCE.md#https-server)), the same code on Windows and Linux. std/http imports it; programs do not need to. **It has not been audited.**

| | |
|---|---|
| Key exchange | X25519; a HelloRetryRequest when the client supports it and sent no key for it |
| Ciphers | TLS_AES_128_GCM_SHA256, TLS_CHACHA20_POLY1305_SHA256. ChaCha20 when the client puts it first or the processor has no AES instructions |
| Certificates | ECDSA P-256 with SHA-256, P-384 with SHA-384 |
| Extensions | SNI, ALPN (`http/1.1`), session tickets, KeyUpdate in both directions |
| Refused with an alert | TLS 1.2 and older (`protocol_version`), no common cipher, group or signature (`handshake_failure`), ALPN without `http/1.1`, everything malformed |
| Not supported | TLS_AES_256_GCM_SHA384, P-256 and post-quantum key exchange, early data (dropped when a client sends it), client certificates, OCSP stapling, certificate compression |

**Sessions.** After a handshake the client gets a ticket, good for 12 hours, with which it connects again without certificate and signature but always with a new key exchange, so a stolen ticket key does not open recorded connections. The ticket key is random, lives only in the memory of the process and changes every 12 hours; after a restart, or at another server of the same site, a client makes a full handshake.

**Structure.** The code never waits for a socket: std/http gives it the bytes that arrive and sends what it wants sent. A connection is one block of shared memory with keys, record numbers and buffers, about 5 KB while idle and 33 KB once large records came, so a WebSocket thread can take it over. An error in the code of a handshake is caught, ends that connection with `internal_error` and is logged as `https: error in a handshake`. A server that never calls `http_tls` does not carry this code: its executable is the same size as before.

**Limits.** A handshake has the 30 seconds of a request, then the connection closes. A connection over `http_max_conns` is closed without the 503 of plain http, which would cost a handshake. Records above 16 KB, 32 records in a row without data, and a ClientHello above 64 KB end the connection. The server changes its key after 8 million records.

`tls_certificate(cert, key)`, `tls_server()`, `tls_feed(s, bytes)`, `tls_reply(s, data)` and `tls_free(s)` run a connection in memory, for tests.

**Tests.** [tests/crypto.lych](../tests/crypto.lych) has the signatures of RFC 6979. [tests/tls_server.lych](../tests/tls_server.lych) has a client of its own that checks what the server sends, and the alert for each kind of wrong message, 6,000 damaged ClientHellos and 3,000 streams of random and wrongly placed records. [tests/tools/tls_check.py](../tests/tools/tls_check.py) uses sockets and other people's clients: Python's ssl, curl, `openssl s_client`, Lychee's client; then 400 handshakes of OpenSSL with the bytes cut, changed, repeated or reordered on the way, floods, 300 clients that stop half way, renewed certificates and the stop. [ws_frames.py](../tests/tools/ws_frames.py) and [http_limits.py](../tests/tools/http_limits.py) run whole over https with `--tls`.

## std/heap

A priority queue: items come out smallest key first. Keys are ints, floats or texts, items are anything.

```
h := Heap[int, str]{}               key type, then item type
heap_push(h, key, item)
heap_pop(h) T                       takes out the item with the smallest key and returns it
heap_key(h) K                       the smallest key          heap_peek(h) T   its item, left in place
heap_len(h) int
```

`heap_pop`, `heap_key` and `heap_peek` need a heap that is not empty (an empty one stops the program with `index out of bounds`): test `heap_len(h) > 0` first. Push and pop take a number of steps that grows with the logarithm of the size. Items with equal keys come out in no particular order. For the largest first, push the negated key.

```
import "std/heap"

fn shortest(adj [][]Edge, from int) []int {
	dist := make([]int, len(adj))
	for i in 0..len(adj) { dist[i] = -1 }
	h := Heap[int, int]{}
	heap_push(h, 0, from)
	while heap_len(h) > 0 {
		d := heap_key(h)
		u := heap_pop(h)
		if dist[u] >= 0 { continue }
		dist[u] = d
		for e in adj[u] {
			if dist[e.to] < 0 { heap_push(h, d + e.cost, e.to) }
		}
	}
	return dist
}
```

## std/deque

A queue with two ends. `remove(xs, 0)` on a list moves every element; these take a constant number of steps on average.

```
d := Deque[int]{}
push_back(d, x)    push_front(d, x)
pop_back(d) T      pop_front(d) T      the deque must not be empty
deque_len(d) int   deque_get(d, i) T   the element at position i from the front
```

## std/linalg

Vectors and matrices of floats, and linear systems. The names are NumPy's. A vector is a `[]float`; a matrix is a `Mat`, one flat list stored row by row.

```
struct Mat { rows int, cols int, data []float }      element (i, j) is data[i * cols + j]
mat(rows [][]float) Mat                 mat([[1, 2], [3, 4]]); to_rows(m) is the inverse
zeros(rows int, cols int) Mat           eye(n int) Mat, the identity
get(m, i, j) float    set(m, i, j, v)   also a.get(i, j) and a.set(i, j, v)
row(m, i) []float     col(m, j) []float      copies

matmul(a Mat, b Mat) Mat                matvec(a Mat, x []float) []float
transpose(m Mat) Mat                    det(a Mat) float
mat_add(a, b)  mat_sub(a, b)  mat_scale(a, s)      element by element, into a new Mat
vec_add(x, y)  vec_sub(x, y)  vec_scale(x, s)      the same for []float
dot(x []float, y []float) float         norm(x []float) float; norm(m.data) is the Frobenius norm

solve(a Mat, b []float) ![]float        the x with a x = b
solve_mat(a Mat, b Mat) !Mat            the same for each column of b
inv(a Mat) !Mat
lstsq(a Mat, b []float) ![]float        least squares: more equations than unknowns
lu(a Mat) !Lu                           struct Lu { l Mat, u Mat, perm []int, rcond float }: row i of l u is row perm[i] of a
lu_solve(f Lu, b []float) ![]float      many systems with the same matrix, one after the other
cholesky(a Mat) !Mat                    the lower l with a = l transpose(l); fails unless a is positive definite
qr(a Mat) Qr                            struct Qr { q Mat, r Mat }, reduced: q has min(rows, cols) columns
eigh(a Mat) !Eigh                       symmetric a: struct Eigh { values []float, vectors Mat }, values going up,
                                        column i of vectors for values[i]
svd(a Mat) !Svd                         struct Svd { u Mat, s []float, vt Mat }, reduced, s going down
```

```
import "std/linalg"

fn main() ! {
	xs := [0, 1, 2, 3, 4]
	ys := [1.1, 2.9, 5.2, 7.1, 8.8]
	c := lstsq(mat(map(xs, x => [1.0, x])), ys)?      // a line through points
	println("y = ${fmt(c[0], 2)} + ${fmt(c[1], 2)} x")
}
```

**Errors.** What depends on the numbers returns an error that names the function, the sizes or the place, and what to do: a singular matrix, one that is not symmetric or not positive definite, nan or infinity in the input. Sizes that do not match are an error in the functions that return one, and stop the program in the others, like an index out of range: `trap: matmul: a is 2x2 and b is 1x3; a needs as many columns as b has rows`. A `Mat` whose `data` does not have rows * cols numbers stops the program in every function that computes with it.

**Singular matrices.** Rounding almost always hides a zero pivot: NumPy answers `solve([[1, 2, 3], [4, 5, 6], [5, 7, 9]], [1, 2, 4])`, which has no solution, with numbers around 10^15. `solve`, `solve_mat`, `inv` and `lu_solve` estimate the condition number and fail when no digit of the answer could be right (`rcond` below 4.4e-16). The estimate compares each row and column in its own units, so `[[1, 0], [0, 1e-20]]` is not called singular. In a test of 2,000 random singular matrices of 2 to 400 rows each had `rcond` below 1.6e-16; the Hilbert matrix of 11 rows, which still leaves one or two digits, has 3e-15 and is solved, that of 13 rows is refused. `lstsq` fails when the columns depend on each other, where NumPy returns the smallest of the many answers.

**Methods and accuracy.** LU with partial pivoting, in recursive halves, with iterative refinement in `solve`; Householder reflections for `qr` and `lstsq`; tridiagonal form and implicit QL for `eigh`; one-sided Jacobi for `svd`, which is slower than LAPACK's method and more exact on small singular values. `tests/tools/diff_linalg.py` compares them with exact fractions and with NumPy; errors stay below 10 n units in the last place times the condition number.

**Speed.** Products, dot products and row operations use AVX2 and FMA when the processor has both, and Lychee code otherwise. Fused operations round once instead of twice and sums are taken in another order, so **the last digits of a result can differ from one processor to another**, and in the playground. Everything runs on one thread; `matmul` is as fast as OpenBLAS on one thread. See [Measurements](MEASUREMENTS.md#linear-algebra-and-solvers).

## std/solve

Equations, integrals, differential equations and minima, with SciPy's names and order of arguments. The names of std/linalg and std/math come with it.

```
brentq(f, a, b) !float                  the x between a and b where f(x) is 0; f(a) and f(b) have different signs
newton(f, x0, df) !float                a root near x0, with the derivative df
fsolve(f, x0 []float) ![]float          f fn([]float) []float: one equation per unknown, all 0 at the result
roots(c []float) ![]Complex             every root of a polynomial, highest power first; struct Complex { re float, im float }
quad(f, a, b) !float                    the integral of f from a to b; a limit may be 1.0 / 0.0 or -1.0 / 0.0
solve_ivp(f, ts []float, y0 []float, tol float) ![][]float      y' = f(t, y) from y0 at ts[0]: y at each time of ts
minimize_scalar(f, a, b) !float         the x between a and b where f is lowest
minimize(f, x0 []float) ![]float        the same for several variables: a low point near x0
```

```
import "std/solve"

fn main() ! {
	println(brentq(x => cos(x) - x, 0, 1)?)
	println(fsolve(v => [v[0] + v[1] - 3, v[0] * v[1] - 2], [0, 1])?)
	// A pendulum: y[0] is the angle and y[1] its speed.
	for y in solve_ivp((t, y) => [y[1], -9.81 * sin(y[0])], [0, 1, 2], [0.5, 0], 1e-8)? { println(y) }
	real := filter(roots([1, -6, 11, -6])?, z => z.im == 0)
	println(map(real, z => z.re))
}
```

- **Every function fails rather than return a number it cannot vouch for**, and the message has the place and the advice: `brentq: f(-1.0) = 2.0 and f(2.0) = 5.0 have the same sign; choose a and b on the two sides of the root`. `brentq` also refuses a pole such as that of 1 / x.
- **There are no options.** Roots are exact to the last digits that f allows. `quad` aims at an error of 1e-10 of the integral; it takes endpoints where f is infinite, such as 1 / sqrt(x) at 0, but not points inside: split the integral there. `minimize` and `minimize_scalar` give about 8 digits of x, half of those of f, as any method that only sees values of f.
- **`solve_ivp`**: `tol` is the error allowed in each step, relative for numbers above 1 and absolute below, so scale variables that are all tiny. An equation with y'' becomes two. The times may go down. The method is explicit (Dormand-Prince 5(4), as SciPy's RK45): equations where one part changes far faster than the rest (chemistry, electronics) take too many steps, and after 500,000 towards one time it stops and says so. There is no method for them yet.
- **`minimize` and `fsolve` take derivatives from f itself**, so f should be smooth, and they find what is near x0: a low point, not always the lowest.
- A root of a polynomial that appears m times has about 16 / m good digits; that is a property of the problem.

## std/csv

```
csv_parse(text str) ![][]str            RFC 4180 rows of fields
csv_text(rows [][]str) str              one row per line, LF line ends, quotes only where needed
```

`csv_parse` accepts LF or CRLF, quoted fields with `""` for a quote, and commas and line breaks inside quotes. A final line break adds no row. An empty line is a row holding one empty field. A CR that is not followed by LF is data, as RFC 4180 has it, and a byte order mark at the start of a file is part of the first field. `csv_parse(csv_text(rows))` gives `rows` back whatever bytes the fields hold, except that a row with no field at all is written as an empty line and so comes back with one empty field. Python's `csv` module differs in three places: it reads an empty line as a row without fields, keeps a stray quote as data where `csv_parse` fails, and ends a row at a lone CR (`tests/tools/diff_csv.py` counts them). It fails on an unterminated quote, text after a closing quote, and a quote inside an unquoted field. The error names the line.

## std/regex

Regular expressions. The pattern is compiled to a small program and run with a simulation that advances all candidate paths together, one byte at a time. The time is at most the text length times the program size, so patterns such as `(a*)*b` or `(a|aa)+$` cannot blow up. The result is the one a backtracking engine gives: the leftmost match, greedy and lazy quantifiers respected, and for alternation the first branch that leads to a match.

```
struct Regex { ... }                    a compiled pattern; reuse it
struct Match { start int, end int, text str, groups []str }
regex_compile(pattern str) !Regex       errors name the position in the pattern
regex_match(re Regex, text str) bool    true when the pattern matches anywhere in the text
regex_find(re Regex, text str) ?Match   the leftmost match, or none
regex_find_all(re Regex, text str) []Match
regex_replace(re Regex, text str, replacement str) str
regex_split(re Regex, text str) []str
```

`start` and `end` are byte offsets, `text` is `text[start..end]`. `groups[0]` is group 1, and a group that did not take part in the match is "". Groups are numbered by their opening parenthesis.

Syntax:

```
abc  .                 literal bytes; . is any byte except newline
[a-z0-9_]  [^abc]      classes and negated classes; ranges, and \d \w \s \D \W \S inside
\d \w \s \D \W \S      digits, [A-Za-z0-9_], space \t \n \r \f \v; the capital letters are the opposites
\n \t \r \f \v \xHH    control characters and a byte in hex
\. \\ \( \[ \$ ...     a backslash before any other punctuation gives that character
^  $                   start and end of the whole text (not of lines)
(...)  (?:...)         group with capture, group without capture
a|b                    alternation
* + ?  {n}  {n,}  {n,m}   repeat; add ? after any of them to make it lazy: *? +? ?? {n,m}?
```

In a class a leading `]` and a leading or trailing `-` are literal, and so is a `-` after `\d`, `\w` or `\s` (`[\d-a]`). A `{` that does not start a valid `{n}`, `{n,}` or `{n,m}` is a literal `{`, which includes `{,3}`. A valid one with nothing before it (`{2}`, `a|{2}`) or right after another quantifier (`a{2}{3}`, `a*{2}`) is the error `nothing to repeat`, as `*` there is. A group holding only an anchor can be repeated (`(?:^)*`), a bare anchor cannot. Not supported: back references, lookahead, flags and word boundaries. Matching is by bytes, so a quantifier after a multi-byte character applies to its last byte only; wrap the character in a group to repeat it.

In `regex_replace`, `$0` is the whole match, `$1` to `$9` are groups (nothing when the group does not exist or did not take part) and `$$` is a dollar sign. Every match is replaced, empty ones included: `a*` on `baac` with `-` gives `-b--c-`. `regex_find_all` moves on by one byte after an empty match. `regex_split` returns the text between matches and ignores empty matches.

Compile errors: `regex: missing ) for the group opened at position 3`, `unmatched )`, `nothing to repeat` (a quantifier with nothing before it, after another quantifier, or after `^` or `$`), `missing ]`, `range out of order`, `bad range`, `unknown escape \q`, `trailing backslash`, `\x needs two hex digits`, `unsupported group syntax`, `repeat range out of order`, `repeat count too large (limit 1000)`, `groups nested too deeply` (limit 200) and `pattern too large` (limit 100000 instructions, for patterns like `((a{1000}){1000})`). Each ends with `at position N`, counted in bytes from 0.

**Loops that can match nothing.** When the body of a loop can match the empty text, as in `(a*)*`, `(a|)+` or `(?:a??|b)+`, engines disagree on which of the possible matches to take: Python and Perl leave the loop after an iteration that used no text, JavaScript refuses such an iteration. std/regex cuts the empty iteration off, which gives a match that starts at the leftmost place and is one of the ways the pattern can match there, but its end and its groups can be those of either family or of neither: `(?:[a-c]??)+[^a]` on `acb` gives `acb` as JavaScript does where Python gives `ac`, and `(a*)*` on `b` leaves group 1 without text. Whether there is a match and where it starts are the same everywhere. Write the loop so that its body always uses text when the exact end matters.

**Time.** One search reads the text once, jumps over the bytes no match can start with, and stops at once when the pattern can only match at the start of the text: `tests/tools/regex_linear.py` times `(a*)*b`, `(a|aa)+$`, `(a+)+$`, `(.*)*x` and others on 1000, 10000 and 100000 bytes and fails when the time grows faster than the text. Two things grow faster by nature. The cost of one byte is the size of the program, so a pattern that grows with the text (`a?a?a?...aaa` written out n times on n letters) takes n times n steps, up to the limit of 100000 instructions. And `regex_find_all`, `regex_replace` and `regex_split` start one search per match, each of which may read far ahead before it settles: `a*b|a` on a text of only `a` reads to the end for every single match. Patterns that look for an end marker which the text may lack are the ones to watch on long texts.

`tests/tools/diff_regex.py` compares the five functions with Python's `re` on random patterns and texts.

## std/template

A small text template engine, meant for HTML.

```
template_render[T](source str, values T) !str        T is a struct, or a map
```

```
struct Column { name str, cards []Card }
struct Page { title str, error ?str, columns []Column }

html := template_render("<h1>{{title}}</h1>{{#error}}<p>{{error}}</p>{{/error}}
{{#columns}}<h2>{{name}}</h2>{{#cards}}<p>{{title}}</p>{{/cards}}{{^cards}}<p>Empty.</p>{{/cards}}{{/columns}}", page)?
```

The names of a template are the fields of the struct: texts, numbers, bools and optionals, structs, and lists of structs, inside lists as deep as you like. Rows of std/db work too, alone or in a list.

```
{{name}}                 the value, escaped for the place where it stands (below)
{{{name}}}               the value as it is
{{#items}}...{{/items}}  the body once for each element of the list `items`
{{^items}}...{{/items}}  the body when the list is empty or not in `lists`
{{#error}}...{{/error}}  with another value: the body once when it is something, not none, "", false or 0
{{^error}}...{{/error}}  the body when it is nothing
{{.}}                    the element itself, in a list of texts or numbers
{{user.name}}            a field of a field
{{url:name}} {{js:name}} {{attr:name}} {{css:name}} {{enc:name}} {{html:name}}   escaping chosen by hand
```

**Escaping by context.** Before rendering, the template's own text is read as HTML to know where each `{{name}}` stands, and the value is escaped for that place:

| Where | Example | Escaping |
|---|---|---|
| Text, quoted attribute value | `<p>{{x}}</p>`, `title="{{x}}"` | `& < > " '` become entities |
| Start of a URL attribute (`href`, `src`, `action`, `formaction`, `poster`, `cite`, `data`, `srcset`...) | `href="{{x}}"` | as text, and a scheme other than http, https, mailto or tel (`javascript:`, `data:`, `vbscript:`) gives `#blocked`; tabs and line breaks inside the scheme do not hide it |
| Inside a JavaScript string in a `<script>` element | `var s = "{{x}}";` | quotes, `\`, `<`, `>`, `&`, `$`, backquote, `/`, `=` and control bytes become `\xHH`, U+2028 and U+2029 become `\u2028` and `\u2029` |
| JavaScript outside a string | `var n = {{x}};` | the same, inside double quotes, so the value is always a string |
| Event attribute (`onclick`...) | `onclick="go('{{x}}')"` | JavaScript escaping, then every sign as an entity |
| `<style>` element or `style` attribute | `color: {{x}}` | every sign as `\HH ` |
| Unquoted attribute value, or inside a tag | `value={{x}}`, `<div {{x}}>` | every sign as `&#N;`, so a space cannot start another attribute |

The prefixes choose by hand: `url` (the scheme check), `js` (inside a string), `attr` (every sign), `css`, `html` (the text escaping) and `enc` (percent-encoding, for a part of a URL: `href="/find?q={{enc:q}}"`). Text before a colon that is not one of these is part of the name, as before. The same functions are public: `escape_attr(s)`, `escape_js(s)` and `safe_url(s)`.

The reading of the HTML is simple: it follows tags, attribute names, quotes, `<script>` and `<style>` elements, comments and the strings of scripts, not the whole HTML grammar. Templates whose HTML is balanced, with values in the places above, are escaped right. A value in a place the reader does not know, such as inside a JavaScript regular expression or comment, gets the escaping of the nearest place it knows. Templates written before 0.10 give the same output, except where a value stood in a script, a style, an event attribute, an unquoted attribute or at the start of a URL attribute, where it is now safe.

Spaces inside the braces are ignored: `{{ name }}`, `{{ url: name }}`. Inside a section the element's values are searched first, then those of the enclosing sections, then `values`. Sections can be nested and the same list can be used at several levels. A section whose list is missing renders nothing. Inserted values are never searched for tags. There is no way to write a literal `{{`.

The whole template is checked before anything is rendered. A name that is in no scope is found while rendering, so one inside a section that is not rendered is not reported. Errors give the byte position of the tag: `template: unknown name 'x' at position 12`, `unclosed tag`, `empty name`, `bad tag` (a brace inside the name), `section {{/b}} closes {{#a}} opened at position 0`, `section {{/a}} was never opened` and `section {{#a}} is never closed`. A name that stands for a list or a struct cannot be printed: the error says to write a section.

## std/url

```
struct Url { scheme str, host str, port int, path str, query str, fragment str }
url_parse(s str) !Url
url_text(u Url) str
url_encode(s str) str                   percent-encodes everything except A-Z a-z 0-9 - _ . ~
query_parse(query str) map[str]str      decoded keys and values
query_text(values map[str]str) str      encoded, in the map's order
```

`url_parse` reads `scheme:[//host[:port]]path[?query][#fragment]`. The scheme is made lower case. The other parts are kept as written and not decoded; `query` and `fragment` do not include the `?` and `#`. `port` is 0 when absent. An IPv6 host keeps its brackets. A URL with no `//` after the scheme, such as `mailto:ann@example.com`, has an empty host and the rest in `path`. A relative URL, user information (`name:password@`), spaces and control characters are errors. A host is required except for `file:`. Between the brackets of an IPv6 host only hex digits, colons (at least one) and dots are accepted, then optionally `%` and a zone name; the address itself is not checked, so `[1:2]` passes. Errors name the position: `url: invalid port at position 9`.

`url_text` writes `//` when there is a host or a port, or the scheme is `file` and the path is empty or starts with `/`, and leaves out an empty query or fragment. For a parsed URL it returns the same text, except for the lower-case scheme, the empty parts it drops (an empty query, fragment or port), a port written with leading zeros, and `file:/path`, which comes back as `file:///path`. `file:a/b` stays `file:a/b`. It does not check a `Url` built by hand: a path that does not start with `/` after a host, or one that starts with `//` without a host, gives a text that reads back differently.

`url_encode` writes `%XX` with capital hex digits and works byte by byte, so non-ASCII text becomes its UTF-8 bytes. A space is `%20`.

`tests/tools/diff_url.py` compares these functions with Python's `urllib.parse`, and `tests/tools/diff_template.py` checks std/template against a second implementation of the rules above.

`query_parse` ignores one leading `?` and empty pieces, turns `+` and `%XX` into the bytes they stand for (a `%` not followed by two hex digits stays), gives a key without `=` the value "", and keeps the first value of a repeated key, as `query_get` in std/http does. `url_decode` and `query_get` are in std/http. The two differ on unusual keys: `query_get` compares the key as it is written in the query, before decoding it, and does not see a key without `=`, so for `first+name=x` or `flag&a=1` use `query_parse`.

## std/db

An embedded database: one file, crash safe, with keys and values at the bottom and tables of rows with indexes on top. It is written in Lychee like the rest of the library; there is no SQLite or other outside code.

```
db := db_open("app.db")?
db_put(db, "greeting", "hello")?
println(db_get(db, "greeting") or "none")

id := db_insert(db, "notes", db_fields(["title", "Buy milk", "user", "ann"]))?
db_index(db, "notes", "user")?
for n in db_select(db, Query{table: "notes", where: "user", eq: "ann", desc: true, limit: 20}) {
	println(n["id"] or "", n["title"] or "")
}
db_close(db)
```

### Opening and closing

```
db_open(path str) !Db        opens the file, creating it when missing; replays the log after a crash
db_close(db Db)              writes everything to the main file, removes the log, closes
```

The database is the file at `path` and its log `path-wal`, created next to it. Only one program at a time can have a database open: a second `db_open` of the same file, from any program, fails until the first one closes it. Using a `Db` after `db_close` stops the program. Without `db_close` nothing committed is lost: the next `db_open` replays the log. A file that is not a database makes `db_open` fail with `db: app.db is not a database or its first page is damaged`.

### Keys and values

```
db_put(db Db, key str, value str) !
db_get(db Db, key str) ?str
db_delete(db Db, key str) !bool                     false when the key was not there
db_scan(db Db, from str, to str, limit int) []DbItem    from <= key < to; to "" means no end
db_prefix(db Db, prefix str, limit int) []DbItem       keys that start with prefix
struct DbItem { key str, value str }
```

Keys and values are any bytes. Keys are ordered by their bytes, as `<` orders strings, and scans return them in that order. `limit` 0 means no limit. A key is at most 999 bytes; a longer one makes `db_put` fail. A value can be as long as memory allows; values longer than about 1 KB are stored in pages of their own.

### Transactions

```
db_begin(db Db)              starts a transaction
db_commit(db Db) !           writes every change since db_begin, all of them or none
db_rollback(db Db)           drops every change since the outermost db_begin
db_transaction(db, f) !T     runs f, a fn() !T: commits when it returns, rolls back when it fails
```

`db_transaction` is the one to use when a step in between can fail. After `db_begin`, a `?` that leaves the function skips `db_commit`, and everything written from then on waits for a commit that never comes and is lost when the program ends.

```
id := db_transaction(db, () => {
	id := db_insert(db, "boards", board)?
	db_insert(db, "members", Member{board: id, user: owner})?
	return id
})?
```

`f` has to return a value, `true` when there is nothing to tell. A `db_transaction` inside another is part of it.

A `Db` works only in the thread that opened it. Used in another one it stops the program (in a handler of `http_serve`, the request) with a message: each copy would have a cache of its own over the same file.

Outside a transaction each change is committed on its own, which means a wait for the disk. Put many changes between `db_begin` and `db_commit` to write them in one go: that is hundreds of times faster. Transactions nest: an inner `db_commit` does nothing, the outer one writes. `db_close` drops a transaction that was never committed. When the log cannot be written, for instance because the disk is full, `db_commit` fails, the transaction is rolled back and the database keeps its state before `db_begin`. Reads inside a transaction see its own changes.

### Tables

A row is a `map[str]str` from field names to values, the same type `std/template` takes. Every row has an `"id"` field, a whole number given by `db_insert`.

```
db_fields(pairs []str) map[str]str                  db_fields(["title", t, "done", "0"]) builds a row
db_insert(db Db, table str, row map[str]str) !int   the new id: 1, 2, 3... per table; also sets row["id"]
db_row(db Db, table str, id int) ?map[str]str       the row with its "id", or none
db_update(db Db, table str, id int, changes map[str]str) !bool   sets the given fields, keeps the others
db_remove(db Db, table str, id int) !bool           false when there was no such row
db_index(db Db, table str, field str) !             keeps an index on a field; builds it from the rows there
db_select(db Db, q Query) []map[str]str             the rows that pass a query
db_count(db Db, q Query) int                        how many rows db_select would return, without decoding them
db_remove_rows(db Db, q Query) !int                 removes the rows of a query, returns how many
db_json(rows []map[str]str) str                     a JSON array of objects; every value is a JSON string
db_select_as[T](db Db, q Query) ![]T                the rows of a query as structs
db_row_as[T](db Db, table str, id int) !?T          one row as a struct, or none
```

`db_insert` and `db_update` also take a struct whose fields are int, float, bool, byte or str, or optionals of these (`?int`): each field becomes a row field, numbers and bools as their text, and a `none` field is left out. With a struct, `db_update` writes every field that is not `none`, zero values and empty texts included: to change only some fields, pass a map of them, or read the row with `db_row_as` first. `db_select_as` and `db_row_as` read rows back by field name, numbers and bools from their text; a field the row lacks is zero, or `none` for an optional, and text that is not a number fails with the field's name. Other field types are a compile error; store a list as `json_encode(list)` in a str field.

Tables need no declaration: a table exists once a row is inserted, and a query on a table without rows returns an empty list. Rows of one table may have different fields, and a missing field reads as `""`. Ids are never given twice in a table, even after a removal. An `"id"` in the row given to `db_insert` or in the changes of `db_update` is ignored. Table and field names must be non-empty, at most 200 bytes and free of zero bytes. Call `db_index` at start-up for the fields that queries test; it does nothing when the index exists.

```
struct Query {
	table str
	where str        the field to test; "" means every row
	eq ?str          where equals eq
	min ?str         where >= min
	max ?str         where <= max
	prefix ?str      where starts with prefix
	order str        the field to sort by; "" means the id
	desc bool        largest first
	limit int        at most this many rows; 0 means all
	offset int       skip this many rows first
}
```

`also` adds a condition, which may have another in turn, and a row has to pass them all:

```
Query{table: "cards", where: "board", eq: id, also: Query{where: "column", eq: "todo"}}
```

An `also` uses only `where`, `eq`, `min`, `max`, `prefix` and its own `also`. The order in which the conditions are written does not matter: the query reads the rows of an `id` or of an indexed field with `eq` when there is one, and tests the others on them.

Fields left out of a `Query` literal are empty, zero or `none`, so a query names only what it needs: `Query{table: "posts", desc: true, limit: 20}` is the 20 newest posts. The tests on `where` that are given must all pass. Rows come sorted by `order`, and rows with equal values in id order (reversed with `desc`).

**Order of values.** A value written the way `str(n)` writes a whole number (`"42"`, `"-7"`, not `"007"` or `"4.5"`) compares as that number, and before any other text. Other text compares by its bytes. This order is used by `min`, `max` and `order`. Store numbers as `str(n)` and they sort as numbers.

**Speed.** A query whose `where` is `"id"` or a field with `db_index` reads only the matching rows; other queries read the whole table. A query in id order with a `limit` stops at the limit, so `Query{table: "posts", desc: true, limit: 20}` reads 20 rows whatever the size of the table. A `prefix` made of digits and `-` cannot use an index (numbers are not stored as text there) and reads the whole table.

### How it works

The file is a B+tree of 4096-byte pages. A commit first appends the images of the changed pages to the log, as one record with a checksum, and waits until the log is on the disk (`FlushFileBuffers` on Windows, `fsync` on Linux). Then it writes the pages into the main file. When the log passes 4 MB the main file is synced and the log starts over. `db_open` replays every complete record of the log, so after a crash, at any moment, each transaction is either fully there or not at all; a record cut short or damaged is ignored with every record after it. A page image of the main file that a crash left half written is replaced by the log. The log and the main file carry the same number, a random one for each database that goes up each time the log starts over, so a log that a deleted or replaced file left behind is dropped and never mixed into another database. A file that is no database is refused and left as it is, with its log. `tests/tools/db_power.py` checks this by losing, at hundreds of moments of a run, any part of what was not synced yet. Up to 4095 page images (16 MB) are cached in memory and searched in place; the pages a transaction changes stay in memory until it commits.

Keys of the tables live in the same tree as the keys of `db_put`, under a different first byte, so they never collide. A row is one entry; an index is one entry per row, its key built from the value and the id.

### Limits

- One program at a time, and one thread: there is no sharing between processes and no locking inside a program.
- The pages a transaction changes stay in memory until the commit: a transaction of a million new short keys and values takes about 250 MB. Commit in batches of some thousands when loading a lot of data.
- The file does not shrink. Pages freed by deletions are reused by later writes; a page that is only partly empty is not merged with its neighbors.
- An index keeps the first 400 bytes of a text value. Queries still compare whole values, but rows whose indexed values share their first 400 bytes come out of an index in id order.
- A page that cannot be read or does not make sense is a runtime error naming the file (`trap: db: damaged page 12 in app.db`): it stops the program, or ends one request of `http_serve`, and closes the database. Writes report their errors through `!`.
- No SQL, no joins, one field per index, and conditions that all have to hold (`also`), not one or the other. For an OR, join two queries in code.

## std/js

Only for programs built with `lyc build --target wasm`; see [WASM.md](WASM.md#javascript).

```
js(code str, args []str) str                  runs JavaScript, the body of a function of `a`, the list of texts; returns its result as text
js_on(code str, args []str, f fn(str)) str    the same, and back(text) in the code, now or later, calls f(text)
```


## std/chip

Only for programs built with `lyc build --target esp32c3`, a microcontroller; see [EMBEDDED.md](EMBEDDED.md#programs-for-the-esp32-c3).

```
pin_out(pin int)                  makes pin 0 to 21 an output
pin_in(pin int, up bool)          an input; with up, held high by the chip until something pulls it low
pin_set(pin int, on bool)         3.3 V or 0 V
pin_get(pin int) bool             the level at the pin, also of an output
reg_read(addr int) int            a register of 32 bits, read once
reg_write(addr int, v int)        writes the low 32 bits of v, once
```

## std/process

Other programs, started directly instead of through the shell. For a command line with pipes and redirections, `run` of the core is shorter.

```
exec(args []str, o Exec) !ExecResult      runs a program and waits for it

struct Exec {                             every field may be left out
	input str                             its standard input
	env map[str]str                       variables added to its environment, or replaced
	shared bool                           it uses this program's input and outputs; nothing is collected
	timeout int                           milliseconds until it is stopped; 0 for no limit
	keep int                              bytes of each output that are kept; 0 keeps all
}
struct ExecResult { code int, out str, err str, timed_out bool }
```

```
r := exec(["git", "log", "-1", "--format=%s"], Exec{})?
if r.code != 0 { fail r.err }
vars := make(map[str]str)
vars["PORT"] = "8080"
code := exec(["server", "--name", "a \"b\" & c"], Exec{env: vars, shared: true})?.code
```

- `args[0]` is a path, or a name that the system looks up in `PATH`. Every other item arrives in the program as one argument, whatever characters it has; nothing is expanded.
- `exec` fails only when the program cannot be started, with the reason of the system: `cannot run gti: No such file or directory (os error 2)`.
- `code` is a signed 32-bit number. On Linux a program that a signal ended gives minus the number of the signal, so that it differs from every exit code.
- At the time limit the program is stopped, with the programs it started when its outputs are collected (on Windows, always), and `timed_out` is true. What it had written by then is in `out` and `err`.
- With `keep`, a longer output keeps its first three quarters of that many bytes and the last quarter, with the line `[... 1234 bytes left out ...]` between them. An endless program then costs no memory.
- With `shared`, Ctrl+C reaches both programs, as with a program started from a script.

## std/web

Websites on top of std/http, with the safe choice as the default and the shortest one. It imports std/http, std/crypto, std/template, std/url, std/encoding, std/fs, std/db, std/json and std/time, so their functions are available too. A complete app with accounts, sessions, uploads, static files and a database is [examples/app.lych](../examples/app.lych).

```
fn handle(req Request, w Web) !Response {
	c := web(req, w)
	if r := c.stop { return r }
	if route(c, "GET", "/") { return web_page(c, PAGE, db_fields(["user", c.session["user"] or ""])) }
	if route(c, "GET", "/notes/:id") { return web_text(c, 200, "note ${c.params["id"]}") }
	if route(c, "POST", "/login") {
		if web_limit(c, "login", 10, 600) { return web_text(c, 429, "too many attempts; wait ten minutes") }
		if password_check(c.form["password"] or "", stored_hash) { web_login(c, c.form["name"] or "") }
		return web_redirect(c, "/")
	}
	return web_text(c, 404, "not found")
}

fn main() ! {
	w := web_setup()?
	w.files = "public"
	http_serve(8080, handle, w)?
}
```

### Settings

```
web_setup() !Web           the key from WEB_KEY (32 characters or more), else from the file web.key,
                           made with 32 random bytes on the first run (mode 600 on Linux)
web_csp() str              the default Content-Security-Policy

struct Web {
	key []byte             encrypts session cookies and signs CSRF tokens; web() stops the program without one
	https bool             Secure cookies, the __Host-session name, HSTS; set by http_tls, set it yourself behind a TLS proxy
	files str              directory of static files served at their path, "" for none
	cache int              max-age of static files in seconds; 0 sends no-cache (checked each time by ETag)
	max_body int           largest request body; 0 is 1 MB, 16 MB the most (see Large uploads)
	max_age int            session lifetime in seconds; 0 is 7 days
	csp str                Content-Security-Policy of HTML answers; "" is web_csp()
	headers map[str]str    added to every answer, replacing the defaults; a value "" removes one
	no_csrf []str          path prefixes whose unsafe requests skip the CSRF check, such as "/api/"
	rate int               most requests a minute from one client address, more get 429; 0 is no limit
	store ?Db              keep sessions in this database instead of in the cookie (web_serve only)
}
```

Fields not given are zero, so `Web{key: k, files: "public"}` is enough. A new key logs everyone out. Keep `web.key` out of version control (this repository's `.gitignore` has it).

### The request

```
web(req Request, w Web) Ctx

struct Ctx {
	req Request    method str    path str
	ip str                     address of the client, also behind a proxy (see Limits)
	query map[str]str          the query string, decoded
	form map[str]str           fields of a urlencoded or multipart body
	files map[str]Upload       files of a multipart body, by field name
	cookies map[str]str
	session map[str]str        the visitor's data; changes go out with the answer
	params map[str]str         parts of the path matched by route
	csrf str                   the session's CSRF token
	stop ?Response             an answer web() already decided
	...                        sid, saved, exp, old_sid, out_cookies: internal
}
struct Upload { name str, type str, size int, data str, path str, field str, is_file bool }
```

`web` reads the cookies, checks the session cookie, parses the query and the form and checks the request. It sets `c.stop`, which the handler returns first, when:

- the request is a GET or HEAD for a file under `w.files` (the file, or 304);
- the client address has sent more than `rate` requests in a minute: 429;
- the body is larger than `max_body`, or than what `http_max_body` allows on that path: 413;
- a multipart body is malformed: 400 with the reason;
- the method is not GET, HEAD, OPTIONS or TRACE and the path does not start with one of `no_csrf`, and the request comes from another site (`Sec-Fetch-Site: cross-site`, or an `Origin` that is `null` or not the `Host` or `X-Forwarded-Host`), or it lacks the session's CSRF token in the form field `csrf` or the header `X-CSRF-Token`: 403.

```
web_form[T](c Ctx) !T      the form fields as a struct: s := web_form[Signup](c)?
```

`web_form` follows the rules of `form_decode` in std/json: numbers and bools are read from the text (`on`, `1`, `yes` and `true` are true), fields left out are zero, and fields that the struct does not have, such as `csrf`, are skipped. An empty input for a number gives 0 in an `int` field and `none` in a `?int` field, so `age ?int` tells "not filled in" from 0; the same holds for `?float`, `?byte` and `?bool`.

A form or file field that appears twice keeps its first value. An `Upload` keeps the browser's file name without folders, control characters, leading dots and spaces and the characters Windows forbids, cut to 200 bytes; still, store files under names of your own. The data is the bytes as sent.

### Large uploads

```
http_max_body(path str, bytes int)      largest body on this path and those below it; "/" is every path
web_save(f Upload, path str) !          keeps an uploaded file, in memory or on disk, under a path of yours
```

```
fn handle(req Request, w Web) !Response {
	c := web(req, w)
	if r := c.stop { return r }
	if route(c, "POST", "/videos") {
		if !has(c.files, "video") { return web_text(c, 400, "no file") }
		web_save(c.files["video"], "videos/${unix_time()}") catch e { return web_text(c, 500, "cannot save") }
		return web_redirect(c, "/")
	}
	...
}

fn main() ! {
	http_max_body("/videos", 2000 * 1048576)
	http_serve(8080, handle, web_setup()?)?
}
```

The limit has to be known before the body is read, which is before the handler runs, so it is not set in the handler but by path, before the server starts. The most specific path wins, and a limit may also be lower than the usual one. `/videos` covers `/videos` and `/videos/x`, not `/videos2`. `http_max_body` replaces `max_body` on its paths, and works with `http_serve` alone.

On these paths each file of a multipart form is written to disk while it arrives: `f.path` names the temporary file, `f.size` its size, and `f.data` is empty. An upload takes 128 KB of memory, whatever its size. Text fields stay in memory (1 MB in all), and so do bodies that are a urlencoded form, JSON or text, up to 16 MB. Any other body, such as `curl -T movie.mp4`, becomes one file: `req.parts[0].path`. Without std/web, `req.parts` has every part of a form, with its `field`.

The temporary files are in `.uploads` below the current directory, so that `web_save` renames instead of copying; the directory is open to its owner only (Linux) and std/web serves no name that starts with a dot. They have random names, and are deleted when the handler returns or fails, when the client goes away, and when the server stops. What a killed server leaves is deleted when the next one starts. So a handler that gives the work to another thread moves the file first, with `web_save` or `move_file` of std/fs.

A body over the limit gets 413 before it is read, and a client that asks first (`Expect: 100-continue`, as curl does) never sends it. An upload may take as long as it needs at 1,000 bytes per second or more. When the disk is full the answer is 507. The files arrive before the handler, or `web()`, can look at the session: anyone may fill the disk up to the limit times the number of connections, for as long as the uploads last, so keep the limit near what the page needs.

### Routes

```
route(c Ctx, method str, pattern str) bool
```

True when the method and path match. `:name` matches one non-empty segment and `*name` at the end matches the rest of the path, even empty; both land in `c.params`, percent-decoded. A GET route also answers HEAD (the server sends the headers without the body). One trailing slash on the path is ignored. Measured with [docs/tokens/count.py](tokens/count.py), a handler with six routes, three of them with parameters, takes 206 tokens with `route` and 319 with the same tests written by hand ([routes.lych](tokens/routes.lych), [routes-if.lych](tokens/routes-if.lych)).

### Answers

```
web_html(c, html str) Response                          200, text/html
web_page(c, template str, values T) Response            a std/template page from a struct or a map; {{csrf}} is there too
web_json(c, status int, body str) Response
web_text(c, status int, text str) Response              text/plain; also for errors
web_redirect(c, path str) Response                      303 to a path of this site
web_file(c, path str) Response                          a file of any size with its content type; 404 when unreadable
web_done(c, r Response) Response                        the same headers and cookies on an answer made by hand
csrf_field(c) str                                       <input type="hidden" name="csrf" value="...">
content_type(path str) str                              by extension; text types say charset=utf-8
```

Every answer made by these functions gets:

- `X-Content-Type-Options: nosniff`;
- for HTML, `Content-Security-Policy` (`web_csp()` or `w.csp`), `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin` and `Cross-Origin-Opener-Policy: same-origin`;
- with `w.https`, `Strict-Transport-Security: max-age=31536000`;
- `Cache-Control: no-store`, except static files;
- the session cookie when the session is new or changed, or less than half of its life is left, and the cookies set with `set_cookie`.

A header already in the answer is kept, and `w.headers` replaces the defaults for the whole site; to change one answer, change `r.headers` after the call, with the names written as above. An HTML answer adds the hidden `csrf` field right after every `<form>` tag whose method is post and whose action stays on the site (no scheme, no `//`), unless the page has a field named `csrf` already, so forms need nothing written for it. `web_page` renders with std/template, so values are escaped by their place in the HTML; a template error answers 500 and is printed on standard error.

`web_redirect` sends only to paths that start with one `/`: `//evil.example`, `/\evil.example`, `https://...`, `javascript:...` and anything with a line break go to `/`, so a `?next=` value cannot send visitors to another site.

### Sessions

The session cookie is `session` (`__Host-session` with `w.https`), HttpOnly, SameSite=Lax, Path=/, with Max-Age of the session lifetime. Its value is the session data, its end time and a random 144-bit id, encrypted with ChaCha20-Poly1305: 16 random bytes, from which and from the key the cookie gets a key of its own, then the sealed text, in base64url. The visitor can neither read nor change it. A cookie that was changed, made with another key, cut or past its end gives a new, empty session, without an error. The CSRF token is an HMAC of the session id, so it is tied to the session and needs no storage.

```
web_login(c Ctx, user str)     new session id and CSRF token, then session["user"] = user
web_logout(c Ctx)              drops the data and starts a new session
```

Call `web_login` after checking a password: the new id means that an id known before the login (session fixation) is worth nothing. Session data lives in the cookie by default, and a browser keeps at most about 4 KB per cookie. Keep ids and small values there. The visitor can keep an old cookie and send it again until it ends, so nothing that may be spent once, such as a credit, belongs in it. With `w.store` set to a Db, the cookie carries only the id and the end time and the data is kept under the key `session:<id>`; `web_logout` then deletes it, so an old cookie is refused even though it opens. Rows of sessions that expire without a logout stay in the database. A Db cannot go to the threads of `http_serve`, so use `store` with `web_serve` or a loop of your own.

### Limits

```
web_limit(c Ctx, what str, most int, seconds int) bool
```

Counts one more `what` from the address of this client and is true when that makes more than `most` within `seconds`, which start at the first one. Call it before the expensive or guessable part:

```
if web_limit(c, "login", 10, 600) { return web_text(c, 429, "too many attempts; wait ten minutes") }
```

`w.rate` does the same for every request, 429 included in `c.stop`. The counts are in memory shared by the threads of the program, 65,536 of them in 1.5 MB made at the first use; they start again when the program does, and several programs each have their own.

The address is `c.ip`. It is that of the connection, unless the connection comes from this machine or a private network (127, 10, 172.16 to 172.31, 192.168): then a proxy is taken to be in front, and the client is the last address of `X-Forwarded-For` that is not private. What a client writes there itself comes before it and is ignored. A proxy that does not send the header makes all clients one. A server that is reached from outside through address translation that hides the client, as some container setups do, sees a private address too, and there a client could name any address. IPv6 clients are counted by their first 64 bits. The limit is per address: it slows down guessing from one place, not from thousands at once, and people behind one address share it, so leave room.

### Cookies

```
set_cookie(c, name str, value str)       HttpOnly, SameSite=Lax, Path=/, Secure with w.https, until the browser closes
set_cookie_with(c, k Cookie)
delete_cookie(c, name str)
web_cookies(header str) map[str]str      the cookies of a Cookie header

struct Cookie { name str, value str, max_age int, script bool, same_site str, path str, domain str }
```

The zero values are the safe ones: `script: true` leaves out HttpOnly, `same_site` is `"Strict"`, `"None"` (which adds Secure) or Lax when empty, `max_age` 0 lasts for the browser session and -1 deletes. A value is written with every byte a cookie may not hold (control bytes, space, `"`, `,`, `;`, `\` and `%`) as `%XX`, and `web()` decodes it again, so a value cannot end the cookie or the header. A name keeps only the bytes a cookie name may have.

### Static files

With `w.files` set, a GET or HEAD whose path names a file below that directory is answered by `web()`. The file is sent in pieces of 128 KB, so its size does not matter, and `Range` requests get their part (see [Files in answers](#files-in-answers)). The answer has the content type from the extension, `ETag` (size and time of the last change), `Last-Modified`, `Cache-Control` (`no-cache`, or `public, max-age=N` with `w.cache`) and 304 when `If-None-Match` or `If-Modified-Since` shows the browser's copy is current. Other paths reach the handler, so a missing file becomes its 404.

```
web_safe_path(dir str, url_path str) ?str      the file a path names, or none
```

The path is percent-decoded once and then refused when any part is empty, `.` or `..` or starts with a dot (`.env`, `.git`), ends with a dot or a space, or holds a backslash, a colon (drive letters and alternate streams), a control byte, `* ? " < > |`, or a `%` (double encoding such as `%252e`); and when a part is a Windows device name (CON, PRN, AUX, NUL, COM1 to COM9, LPT1 to LPT9, with any extension). Directories are never listed: a path to one opens nothing and goes to the handler. Symbolic links inside the directory are followed, so do not put links to other places there.

### Files in answers

```
Response{status: 200, file: "videos/intro.mp4"}
```

A `Response` with `file` sends that file instead of `body`, from any handler of `http_serve` or `web_serve`; `web_file` and the static files of std/web use it. The worker reads and sends 128 KB at a time and holds no more than that of the file. The content type comes from the extension unless `type` is set. A file that cannot be opened answers 404. The path is opened as given: for a path that comes from a request, use `web_safe_path` or `w.files`.

A GET with a `Range` header gets `206 Partial Content` for one range (`bytes=0-99`, `bytes=100-`, `bytes=-100`), and `416` with `Content-Range: bytes */SIZE` when the range starts after the end. Several ranges, other units and malformed headers get the whole file, which the standard allows. `If-Range` is compared with the `ETag` (exactly; a weak one never matches) and the `Last-Modified` of the answer, so a download interrupted before the file changed starts again; `web_file` and static files set both. On Windows a file being sent cannot be deleted, renamed or opened by `write_file` until the client has it. A handler called directly, as in a test, returns `file` and an empty `body`.

### One thread for the handler

```
web_serve(port int, handler fn(Request, T) !Response, state T) !
```

Like `http_serve(port, handler, state)`, but the handler runs on the calling thread, one request after the other, and `state` is never copied, so it may hold a `Db`. It returns after Ctrl+C or SIGTERM, as `http_serve` does: close the database after it. The workers of `http_serve` still read and write the connections, so a slow client holds a worker, not the handler. The price is that requests are answered one at a time. It fails when the port cannot be opened.

```
struct App {
	web Web
	db Db
}

fn main() ! {
	app := App{web: web_setup()?, db: db_open("app.db")?}
	web_serve(8080, handle, app)?
}
```

### Limits of the server

std/http enforces these for every server, and std/web adds the body limit of `max_body`:

| | `http_serve` | `http_accept` and `http_read` |
|---|---|---|
| Request head (request line and headers) | 64 KB | 64 KB |
| Header lines | 100 | 100 |
| Body | 16 MB, or `http_max_body` | 16 MB |
| `Transfer-Encoding` in a request | 411 | refused |
| Two different `Content-Length` | 400 | refused |
| Time a client may stay silent | 30 s (60 s for a WebSocket, which gets a ping first) | 30 s per wait |
| Time for a whole request | 30 s, and 1 s more per 1,000 bytes received: then 408 | none |
| Open connections, WebSockets included | 10,000 on Linux, 2,000 on Windows: then 503 | none |

`http_serve` answers a request over a limit (431 for the head and the header lines, 413 for the body) before it reads the rest, and closes the connection. `http_max_conns(n)`, before the server starts, changes the number of open connections. On Linux the server raises its own limit of open files as far as the system lets it, and never accepts more connections than fit; on Windows each connection takes a thread.

Memory follows what a client sends, not the length it announces. A client that sends requests and takes no answers has its next requests wait after 1 MB of answers, and is closed when it sends more than 1 MB on top. The buffers of large requests, and on Windows the threads of a wave of connections, are given back after it.

Answer headers cannot carry line breaks: a value with `\n` is sent as several header lines with the same name (that is how several `Set-Cookie` go out), CR and NUL are dropped, and characters that may not appear in a header name are removed from it. A HEAD request gets the headers of the GET answer without its body.

Not done yet: there is no limit per client address, so one machine can take all the connections, and no rate limit on logins; a proxy in front (nginx, Caddy) can do both. With `web_serve` a runtime error in the handler ends the program, because the state that stays in use, such as a database in the middle of a transaction, may be half changed.

### Tests

[tests/web.lych](../tests/web.lych) starts the test program again as a server and talks to it with the HTTP client: escaping of an XSS payload in each place of a page, the security headers, CSRF with the token missing, wrong, empty, from another session, without the cookie, and with a foreign `Origin` or `Sec-Fetch-Site`; sessions with one byte changed, another key, a forged payload, an expired cookie, login and logout, and the database store with a replayed cookie after logout; uploads, a body over `max_body` and one over 16 MB; static files with content types, ETag, 304 and HEAD, and sixteen paths over the network that try to list a directory, read a dot file or leave the directory (with more cases tested on `web_safe_path` directly); CR and LF in a header, a cookie value and a redirect; 120 header lines and a chunked request. [tests/tools/http_limits.py](../tests/tools/http_limits.py) works from raw sockets: uploads cut at every kind of place, temporary files after each way an upload can end, the memory of large uploads, and each limit of the table. [tests/template_ctx.lych](../tests/template_ctx.lych) has the escaping of each context and [tests/password.lych](../tests/password.lych) the RFC 7914 vectors.

## std/ws

WebSockets (RFC 6455) on the port of `http_serve` or `web_serve`. It imports std/http. A chat with its page is [examples/chat.lych](../examples/chat.lych).

```
import "std/ws"

fn chat(ws Ws, name str) ! {
	ws_join(ws, "chat")
	while true { ws_broadcast("chat", "${name}: ${ws_read(ws)?}") }
}

fn handle(req Request) !Response {
	if req.path == "/ws" { return ws_accept(req, chat, query_get(req.query, "name") or "guest") }
	return Response{status: 200, type: "text/html", body: PAGE}
}

fn main() ! {
	http_serve(8080, handle)?
}
```

```
ws_accept(req Request, handler fn(Ws, T) !, state T) Response    return it from the request handler
ws_read(ws Ws) !str                  the next message; fails when the connection is over
ws_send(ws Ws, text str) !           fails when the connection is over
ws_send_binary(ws Ws, data str) !    the bytes of data, as read_file returns them
ws_close(ws Ws, code int, reason str)
ws_join(ws Ws, room str)             a room is a name; it exists while a connection is in it
ws_leave(ws Ws, room str)            a connection that ends leaves its rooms
ws_broadcast(room str, text str)     to every connection in the room, from any thread
ws_broadcast_binary(room str, data str)
ws_count(room str) int               connections in the room
ws_messages(ws Ws) chan str          the messages as a channel, to wait for other channels too
ws_connect(url str) !Ws              a client for ws://, for tests and programs

struct Ws {
	req Request      the request that opened it: ws.req.query, ws.req.headers
	binary bool      whether the last message read was binary
	max int          largest message in bytes; 0 is 1 MB
	timeout int      ms that ws_read waits for a message; 0 waits for ever
	...              link: internal
}
```

### The life of a connection

`ws_accept` checks the handshake and returns the answer: 101; 426 when the request is not a WebSocket handshake of version 13; 400 for a bad key; 403 for another site (below). Once the 101 is sent the connection leaves the workers of `http_serve`, and `handler(ws, state)` runs on a new thread with a copy of `state`, like `spawn`. `state` can be a name, a struct, a channel to the thread that owns the database; pass `0` when there is nothing to pass.

The connection closes when the handler returns (code 1000) or fails. `ws_read` and `ws_send` fail once the connection is over, so `?` on them ends the handler, and that error is not printed. To do something at the end, catch it: `text := ws_read(ws) catch e { break }`. The error text has the close code and reason, `websocket closed (1001 going away)`; 1006 means the connection was lost, 1005 a close without a code. Any other error, and a runtime error, is printed to stderr with the path and closes with 1011; the server goes on.

`ws_read` and `ws_send` do the rest by themselves: fragments are joined, pings answered, a close frame answered with its code. A client silent for 30 seconds gets a ping, and after 60 seconds of silence it is dropped. A handler that only sends sees pings and the close when it sends. With `ws.timeout` set, `ws_read` fails with exactly `websocket: no message` when none comes in time and the connection stays open, for a handler that has something to do in between.

When the program is asked to stop, every connection gets a close frame with code 1001, and `http_serve` waits for the handlers as it does for requests, 10 seconds at most.

### Other threads

A `Ws` can be passed to `spawn` or sent on a channel. Any thread may use `ws_send` and `ws_close` on it; only the thread of the connection reads. `ws_broadcast` needs no `Ws` at all, so a thread that watches something can tell every visitor: `ws_broadcast("prices", json_encode(p))`. All members of a room get its messages in the same order.

A handler that answers its client and also passes on what another thread sends waits for both with `select`:

```
fn board(ws Ws, news chan str) ! {
	msgs := ws_messages(ws)
	while true {
		i := select(msgs, news, 30000)
		if i == 0 { answer(ws, recv(msgs)?)? }
		if i == 1 { ws_send(ws, recv(news)?)? }
	}
}
```

`ws_messages` starts a second thread that reads; `ws_read` may not be used after it. The channel holds 16 messages, then the client waits, and it closes when the connection is over, which ends the handler through `recv(msgs)?`. When a room is enough, `ws_broadcast` is simpler and needs no channel and no second thread.

A slow client holds up only itself. From its own thread `ws_send` waits for it when more than 1 MB is waiting, up to 30 seconds without progress. From other threads, and in a broadcast, nothing ever waits: a client that has more than 4 MB waiting is dropped. A broadcast message is stored once for the whole room.

### Safety

- **Other sites.** Browsers let any page open a WebSocket to any server, with the visitor's cookies, and CSRF tokens do not cover it. `ws_accept` answers 403 when `Origin` is not the `Host` (or the `X-Forwarded-Host` of a proxy). Programs that are not browsers send no `Origin` and pass. To allow another site, check `req.headers["origin"]` yourself and `delete(req.headers, "origin")` before `ws_accept`.
- **Who it is.** With std/web, call `web(req, w)` first and pass `c.session["user"]` as the state; refuse before `ws_accept` when nobody is logged in.
- **Broken input** closes the connection: 1002 for frames without a mask, reserved bits, unknown opcodes, control frames over 125 bytes or in fragments, a continuation of nothing, a message inside a message, lengths not in the shortest form, bad close codes; 1007 for text that is not UTF-8; 1009 for a message over `ws.max`, refused from its length before the data is read. Memory grows with the bytes that arrive, not with the length announced.
- **Text.** Messages come from strangers: show them with `textContent`, not `innerHTML`. `ws_send` refuses text that is not UTF-8, because the browser would close the connection.

### Limits

One thread per connection. 1,000 open connections took 28 MB of memory on Windows (208 MB reserved) and 17 MB on Linux, and 3 to 6% of one core while idle; they count among the open connections of the server, which `http_max_conns` limits. No compression (`permessage-deflate`) and no HTTP/2. `ws_connect` has no TLS (`wss://`), and a connection it opened stays open until `ws_close`; servers get TLS from a proxy, which passes `ws://` on. For a subprotocol, set it on the answer: `r := ws_accept(...)`, `r.headers["Sec-WebSocket-Protocol"] = "x"`.

### Tests

[tests/ws.lych](../tests/ws.lych) runs a server on a thread and talks to it with `ws_connect`, which is also the way to test your own handlers. [tests/tools/ws_frames.py](../tests/tools/ws_frames.py) sends raw bytes with Python's `socket`: 13 handshakes, every illegal frame above, ill-formed UTF-8, a character cut across fragments, 60 random splits of a message, bytes one by one, 200 connections of random bytes, a chat of 20 clients checked for order, a member that does not read, 200 MB to one client, the stop with a connection open, and Range requests with pipelining and stuck downloads.
