# Standard library modules

Modules beyond the core. Each is written in Lychee, has no `extern` declarations and works on any operating system (std/crypto asks the system only for random bytes). Import one with `import "std/name"`. `lychee summary std/name` prints its signatures. Names starting with `__` inside a module are internal.

## std/math

Float functions. Angles are in radians. Absolute error is below 1e-12 on ordinary inputs. Overflow gives `inf` and a domain error gives `nan`. `sqrt`, `floor`, `ceil`, `round`, `min`, `max` and `abs` are in the core.

```
PI                                  3.141592653589793 (constant)
E                                   2.718281828459045 (constant)
pow(x float, y float) float         x to the power y; a negative x needs a whole y, else nan
exp(x float) float                  e to the power x
ln(x float) float                   natural logarithm; 0 gives -inf, negative gives nan
log10(x float) float                base 10 logarithm; exact for powers of ten
sin(x float) float                  cos(x float) float      tan(x float) float
atan(x float) float                 in (-pi/2, pi/2)
atan2(y float, x float) float       angle of the point (x, y), in (-pi, pi]; y comes first
gcd(a int, b int) int               greatest common divisor, never negative; gcd(0, 0) is 0
clamp(x int, lo int, hi int) int    x limited to lo..hi
clamp_float(x float, lo float, hi float) float
```

The constants are functions because the compiler accepts only int, text and bool in `const`. `sin`, `cos` and `tan` lose accuracy beyond about a million radians.

## std/time

```
struct Date { year int, month int, day int, hour int, minute int, second int, weekday int }
```

`weekday` is 0 for Sunday up to 6 for Saturday. All times are UTC in the proleptic Gregorian calendar.

```
date_from_unix(t int) Date              seconds since 1970-01-01; negative values work
date_to_unix(d Date) int                ignores weekday; fields out of range carry over
date_iso(d Date) str                    2026-12-18T20:43:56Z
date_parse_iso(s str) !Date             2026-12-18, 2026-12-18T20:43:56 or with a final Z; a space may replace T; fields are checked
weekday_name(weekday int) str           "Sunday" to "Saturday", "" when out of range
month_name(month int) str               "January" to "December", "" when out of range
days_in_month(year int, month int) int  0 when month is not 1..12
is_leap_year(year int) bool
```

## std/encoding

```
hex_encode(data []byte) str             lower-case, two characters per byte
hex_decode(s str) ![]byte               accepts either case; odd length or other characters fail
base64_encode(data []byte) str          standard alphabet with = padding
base64_decode(s str) ![]byte            fails on bad length, bad characters, misplaced padding or non-zero trailing bits
base64url_encode(data []byte) str       alphabet with - and _, no padding
base64url_decode(s str) ![]byte         fails on =, the standard + and / characters, bad length or non-zero trailing bits
```

## std/hash

```
sha256(data []byte) []byte              the 32-byte digest
sha256_hex(s str) str                   digest of the text as 64 hex characters
fnv1a(s str) int                        32-bit FNV-1a of the text bytes, from 0 to 4294967295
```

## std/crypto

Hashes, message authentication, encryption, key exchange and signature checks, written in Lychee. It is the cryptography under https on Linux. The code avoids branches on secret data in X25519, but it was not reviewed for side channels; it is meant for clients, not for keeping long-term secrets.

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
```

`hash` is `"sha256"`, `"sha384"` or `"sha512"` and `digest` is the hash of the signed message. RSA keys are the big-endian modulus and exponent; an ECDSA key is the uncompressed point (`04`, x, y) and the signature is DER. SHA-256 itself is in std/hash. There is no signing and no key generation besides X25519.

Speed, on 16 KB messages (see [README](../README.md#https-and-cryptography)): ChaCha20-Poly1305 about 200 MB/s, AES-128-GCM about 90 MB/s and SHA-256 about 150 MB/s on Linux, which is 5, 30 and 10 times slower than OpenSSL with its assembly. AES uses lookup tables, not the processor's AES instructions.

## std/x509

Certificates in DER form, for the TLS client of Linux. It works on Windows too.

```
struct X509Cert { der, tbs, sig_alg, sig, issuer, subject, not_before, not_after, key_alg, key, key_e, is_ca, dns, ips, server_ok, sign_ok }
x509_parse(der []byte) !X509Cert
x509_signed_by(c X509Cert, issuer X509Cert) bool
x509_host_ok(c X509Cert, host str) bool          DNS names with a leading `*.` for one label, IPv4 addresses
x509_verify(chain []X509Cert, roots []X509Cert, host str, now int) !
pem_certificates(text str) [][]byte              the DER of each CERTIFICATE block
```

`x509_verify` takes the chain as a server sends it, its own certificate first, and fails with the reason: wrong host, expired, not meant for a server, not from a trusted authority. It checks every signature, the validity dates of each certificate, the CA flag and key usage of the issuers and the extended key usage of the server certificate. It does not check revocation or name constraints, and it does not fetch missing intermediates.

## std/csv

```
csv_parse(text str) ![][]str            RFC 4180 rows of fields
csv_text(rows [][]str) str              one row per line, LF line ends, quotes only where needed
```

`csv_parse` accepts LF or CRLF, quoted fields with `""` for a quote, and commas and line breaks inside quotes. A final line break adds no row. An empty line is a row holding one empty field. It fails on an unterminated quote, text after a closing quote, and a quote inside an unquoted field. The error names the line.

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

In a class a leading `]` and a leading or trailing `-` are literal. A `{` that does not start a valid `{n}`, `{n,}` or `{n,m}` is a literal `{`. Not supported: back references, lookahead, flags and word boundaries. Matching is by bytes, so a quantifier after a multi-byte character applies to its last byte only; wrap the character in a group to repeat it.

In `regex_replace`, `$0` is the whole match, `$1` to `$9` are groups (nothing when the group does not exist or did not take part) and `$$` is a dollar sign. Every match is replaced, empty ones included: `a*` on `baac` with `-` gives `-b--c-`. `regex_find_all` moves on by one byte after an empty match. `regex_split` returns the text between matches and ignores empty matches.

Compile errors: `regex: missing ) for the group opened at position 3`, `unmatched )`, `nothing to repeat` (a quantifier with nothing before it, after another quantifier, or after `^` or `$`), `missing ]`, `range out of order`, `bad range`, `unknown escape \q`, `trailing backslash`, `\x needs two hex digits`, `unsupported group syntax`, `repeat range out of order`, `repeat count too large (limit 1000)`, `groups nested too deeply` (limit 200) and `pattern too large` (limit 100000 instructions, for patterns like `((a{1000}){1000})`). Each ends with `at position N`, counted in bytes from 0.

An empty iteration of a loop is cut off, so `(a*)*` on `b` leaves group 1 unset instead of empty.

## std/template

A small text template engine, meant for HTML.

```
template_render(source str, values map[str]str) !str
template_render_list(source str, values map[str]str, lists map[str][]map[str]str) !str
```

```
{{name}}                 the value, with & < > " and ' escaped
{{{name}}}               the value as it is
{{#items}}...{{/items}}  the body once for each element of the list `items`
{{^items}}...{{/items}}  the body when the list is empty or not in `lists`
```

Spaces inside the braces are ignored: `{{ name }}`. Inside a section the element's values are searched first, then those of the enclosing sections, then `values`. Sections can be nested and the same list can be used at several levels. A section whose list is missing renders nothing. Inserted values are never searched for tags. There is no way to write a literal `{{`.

The whole template is checked before anything is rendered. Errors give the byte position of the tag: `template: unknown name 'x' at position 12`, `unclosed tag`, `empty name`, `section {{/b}} closes {{#a}} opened at position 0`, `section {{/a}} was never opened` and `section {{#a}} is never closed`. `template_render` is `template_render_list` with no lists.

## std/url

```
struct Url { scheme str, host str, port int, path str, query str, fragment str }
url_parse(s str) !Url
url_text(u Url) str
url_encode(s str) str                   percent-encodes everything except A-Z a-z 0-9 - _ . ~
query_parse(query str) map[str]str      decoded keys and values
query_text(values map[str]str) str      encoded, in the map's order
```

`url_parse` reads `scheme:[//host[:port]]path[?query][#fragment]`. The scheme is made lower case. The other parts are kept as written and not decoded; `query` and `fragment` do not include the `?` and `#`. `port` is 0 when absent. An IPv6 host keeps its brackets. A URL with no `//` after the scheme, such as `mailto:ann@example.com`, has an empty host and the rest in `path`. A relative URL, user information (`name:password@`), spaces and control characters are errors. A host is required except for `file:`. Errors name the position: `url: invalid port at position 9`.

`url_text` writes `//` when there is a host or a port, or the scheme is `file`, and leaves out an empty query or fragment. For a parsed URL it returns the same text, except for the lower-case scheme and the empty parts it drops.

`url_encode` writes `%XX` with capital hex digits and works byte by byte, so non-ASCII text becomes its UTF-8 bytes. A space is `%20`.

`query_parse` ignores one leading `?` and empty pieces, turns `+` and `%XX` into the bytes they stand for (a `%` not followed by two hex digits stays), gives a key without `=` the value "", and keeps the first value of a repeated key, as `query_get` in std/http does. `url_decode` and `query_get` are in std/http.
