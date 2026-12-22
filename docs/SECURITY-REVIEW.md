# Security review

What was checked in the parts of Lychee that meet hostile input or hold secrets, how, what was found, and what was not checked. The work was done in December 2026, after version 0.12, by the project itself. **It is not an audit by an outside party, and the cryptography and TLS remain unaudited.** A review by the authors of a program finds the mistakes they can imagine.

Every check below is a program in this repository that anyone can run again. The continuous integration runs a short form of each.

| What | Tool | Size of the run |
|---|---|---|
| Raw memory in the standard library | `LYCHEE_INTERP=check` on every file of `tests/` | all suites, on Linux |
| The checking mode itself | `tests/tools/memory_check.py` | 19 planted bugs, all caught |
| Machine code routines | `tests/tools/stub_bounds.py` | 14 routines, each buffer against a closed page |
| Parsers | `tests/tools/fuzz_parsers.py`, `tests/tools/fuzz_tls.py` | 18 parsers, 300 to 32,000 damaged inputs each, and 400 damaged handshakes |
| Certificates and TLS 1.3 client | `tests/tools/tls_rules.py` | 164 cases, one rule each |
| Constant time | `tests/tools/constant_time.py` | 12 uses of secrets, 7 planted leaks |
| Arithmetic of the cryptography | `tests/tools/diff_crypto.py`, `diff_stubs.py` | against Python and the `cryptography` package |

## Raw memory

User code has no pointers and every index is checked. The standard library reaches memory through intrinsics (`__ld`, `__st`, `__copy` and others) that nothing checks in a native program, so a mistake there breaks the promise for everybody.

- **Where it is.** Thirteen files of `std/` use raw memory or `extern`: crypto, db, fs, hash, http, http_client, linalg, os_linux, os_windows, prelude, tls_linux, tls_windows and ws. A unit test (`raw_memory_stays_in_known_files` in `src/main.rs`) fails when another file starts to.
- **The checking mode.** The interpreter with `LYCHEE_INTERP=check` looks up every load, store, copy, fill, reference count and system call buffer in a map of what may be touched, byte by byte. Blocks have exactly the size asked for, are surrounded by unusable bytes, and stay unusable after they are freed. List literals keep the rounded size that the compiler gives them. It runs the optimized form of the program, so an index check removed by mistake would show too. [PLAYGROUND.md](PLAYGROUND.md#checking-memory) describes it.
- **Found by the suites:** nothing in version 0.12. After the header of a block became one word, two places that still read the old size: the list of started threads could be written past its end. **Found by fuzzing under it, and by reading:** a damaged database file could make lookups read past a page, and ciphers read past a key or a nonce that was too short. Both are fixed: every slot, cell, key and value of a page is checked before use, and a wrong length stops the program with a message.
- **Machine code.** The routines for AES, GHASH, SHA-2, ChaCha20, Poly1305, X25519, modular arithmetic and matrices do not run in the interpreter. They were run with every buffer placed right before and right after a page that cannot be touched, for 39 lengths. Nothing was found.

## Parsers

Each case takes a valid input and changes one to eight places: bytes, bits, pieces cut out, repeated or inserted, large numbers, tokens of the format. A parser may refuse the input. It may not stop with a runtime error, touch memory that is not its own, take long, or give a result it cannot read back itself.

| Input | Functions | Found |
|---|---|---|
| JSON, typed JSON, forms, queries, cookies | std/json, std/url, std/web | nothing |
| URL, CSV, base64, hex, numbers, dates | std/url, std/csv, std/encoding, std/time | nothing |
| Templates, regular expressions | std/template, std/regex | nothing; the time stays in line with the text (`regex_linear.py`) |
| HTTP requests in pieces of any size, multipart forms | the server of std/http | header lines accepted that other programs read in another way (below) |
| HTTP answers, chunked bodies | the client of std/http | a chunk longer than its size, bytes after an answer, headers without an end (below) |
| WebSocket frames | std/ws | nothing |
| Database file and its log | std/db | reads past a page, trees and chains that go in circles, lengths that ask for all the memory |
| PEM, certificates, signatures, stored password hashes | std/x509, std/crypto | two PEM marks that share their dashes ended the program; for certificates see the rules below |
| TLS records, the ServerHello, encrypted messages | std/tls on Linux | messages cut short ended in a runtime error instead of a failed connection |

A damaged database is a runtime error that names the file and closes the database. Under `http_serve` that ends one request and not the program.

HTTP on both sides now follows RFC 9112 where programs in a chain could disagree about where a message ends. The server refuses a space before the colon, folded lines, CR or LF alone, zero bytes, and lines without a name. The client checks the end of every chunk, takes a length only as digits, limits the headers of an answer to 1 MB, does not use a connection again when more came than the answer, and refuses a URL, a method or a header with a line break in it. Templates, sessions, CSRF and paths of static files have their own attack cases in `tests/`.

## Certificates: RFC 5280 and RFC 6125

`x509_verify`, used by the https client on Linux. Windows uses SChannel, the system's own.

| Rule | State |
|---|---|
| Signature of each certificate by the key of its issuer (6.1.3 a 1) | checked: RSA PKCS #1 v1.5 and ECDSA with SHA-256, SHA-384 or SHA-512; SHA-1 and MD5 are refused |
| The same algorithm inside and outside the signed part (4.1.1.2) | checked, new |
| Validity of every certificate, root included (6.1.3 a 2) | checked |
| Issuer and subject names (6.1.3 a 4) | checked, byte for byte |
| Several possible issuers | every path is tried, with at most 32 signature checks, new |
| Basic constraints: CA flag (6.1.4 k) | checked |
| Path length (6.1.4 l, m) | checked, new |
| Key usage: certificate signing (6.1.4 n); digital signature in the server's certificate (RFC 8446, 4.4.2.2) | checked; the second is new |
| Extended key usage, in intermediates too | checked; in intermediates new |
| Name constraints for DNS names, addresses and directory names (4.2.1.10) | checked, new; constraints on other kinds of names refuse certificates that have such names |
| Unknown critical extensions (4.2) | refused, new |
| The same extension twice, extensions before version 3 | refused, new |
| DER: shortest lengths, nothing after the end, whole bytes in signatures and keys | checked, new |
| Key size: RSA of 2048 to 8192 bits, P-256, P-384 | checked, new |
| Host names: only from the subject alternative names, `*.` for exactly one label, never right under a top level name | checked |
| IPv4 addresses only against address entries | checked |
| Certificate policies, policy constraints and mappings (6.1.3 d to f) | not processed: any policy is accepted, and critical policy constraints or mappings refuse the certificate |
| Revocation: CRL, OCSP (6.3) | not checked |
| RSA-PSS signatures on certificates, Ed25519, P-521 | not supported: refused |
| IPv6 addresses as host | not supported: refused |
| Certificate Transparency | not checked |

All 148 roots of a current Linux distribution are read and accepted, and two real chains, with their dates, are in `tests/x509.lych`.

## TLS 1.3 client: RFC 8446

`std/tls_linux.lych`. Each line has one or more cases in `tls_rules.py`, with the alert that the client has to send.

| Rule | State |
|---|---|
| Record sizes, types and versions; no empty handshake records; padding (5.1, 5.2, 5.4) | checked; the exact limits are new |
| `change_cipher_spec`: one byte 1, only during the handshake, never encrypted (5) | checked, new |
| No message across a change of keys (5.1) | checked, new |
| No other record between the pieces of a handshake message (5.1) | checked, new |
| ServerHello: legacy version, echo of the session id, compression, cipher offered, no extension that was not asked for, none twice (4.1.3, 4.2) | checked; the cipher was before, the rest is new |
| Downgrade (4.1.3) | only TLS 1.3 is accepted, whatever the server random says |
| Key share: the group offered, its length, no result of zeros (4.2.8, 7.4.2) | checked |
| HelloRetryRequest (4.1.4) | not supported: the connection fails with a clear message |
| EncryptedExtensions: allowed extensions, the ALPN protocol offered (4.3.1, RFC 7301) | checked, new |
| The only order of messages there is, each once (4, 4.4) | checked, new |
| CertificateRequest answered with an empty certificate (4.4.2) | done |
| Certificate: empty context, lengths, no extensions that were not asked for | checked, new |
| CertificateVerify over the transcript, with a scheme that was offered and fits the key; no PKCS #1 v1.5 (4.4.3) | checked |
| Finished, compared in constant time (4.4.4) | checked |
| After the handshake: tickets dropped, KeyUpdate followed and answered, anything else refused (4.6) | checked; refusing is new |
| New keys before the limit of AES-GCM (5.5) | after 2^24 records, new |
| Alerts sent on failure (6.2) | done, new |
| An end without `close_notify` is an error (6.1) | done, new, on Windows too |
| 0-RTT, resumption, client certificates, P-256 key exchange | not offered |

## Constant time

Under the checking mode a program can mark bytes as secret. The interpreter follows everything computed from them, through registers and memory, and stops the program when a secret decides a branch, an address, the length of a copy, or the operands of a division.

- **Clean:** SHA-256, SHA-384, SHA-512, HMAC, HKDF, PBKDF2, ChaCha20, Poly1305, both AEAD ciphers, X25519, the comparisons `same_bytes` and `same_text`, and the key schedule and records of TLS.
- **Changed to get there:** AES without the AES instructions, and its key schedule always, read tables at addresses that depend on the key. AES now runs on bits and GHASH on multiplications. On processors without the AES instructions that takes AES-128-GCM from about 64 to 38 MB/s; with them nothing changes. The last step of Poly1305 had a branch.
- **Not for secrets:** the arithmetic modulo a number (`__mont_mul` and what is built on it) in the form that the interpreter runs, and the checks of RSA and ECDSA signatures, which handle public numbers only. scrypt reads memory by the password, by design (RFC 7914).
- **Machine code:** the routines were read. Their branches are loops over public lengths, and the one over the bits of X25519 has a fixed count. No tool followed secrets through them.
- What a processor does below the level of instructions (speculation, power, frequency) was not looked at.

## Web applications

- **Commands.** `run` and `start` take a list, `run(["git", "log", name])`, and then no shell reads the arguments. A zero byte in an argument or in a variable of the environment is an error, since the system would read what follows as something else. On Windows a program undoes the quoting of its command line itself, and batch files are read again by `cmd.exe`, whose rules differ; `tests/proc.lych` covers both with 44 hard arguments, and 12,000 random ones made of the characters that matter were tried once by hand. Programs are never looked for in the current directory.
- **Sessions** are encrypted with ChaCha20-Poly1305, with a key for each cookie made from the key of the site and 16 random bytes.
- **Limits** per client address: `web_limit` for logins and `Web.rate` for all requests. They do not stop an attack from many addresses, and a limit per account is left to the program, since it lets anybody lock an account.

## What was not checked

- **By anybody outside.** No other people have reviewed any of this.
- `std/os_windows.lych` and `std/tls_windows.lych` were read, and run by the ordinary suites, but the checking mode does not reach them: it runs the Linux system layer.
- The compiler: that the machine code it writes does what the interpreter did ([TODO](../TODO.md) 19.10). The differential tests of the optimizer cover part of it.
- Certificate revocation and the other lines marked "not" above.
- The answers of name servers: they are read without memory errors, but an attacker on the way can forge them, as with any DNS without DNSSEC; https does not rely on them.
- Secrets left in freed memory. Keys are not wiped when a connection ends.
- Known attacks as packaged by others (tlsfuzzer, Wycheproof, x509-limbo): the tests here are the project's own.
- Resource limits of the client: an answer without an end is read until the memory is full.
