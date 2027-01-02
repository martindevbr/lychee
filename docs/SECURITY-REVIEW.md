# Security review

What was checked in the parts of Lychee that meet hostile input or hold secrets, how, what was found, and what was not checked. The work was done in December 2026, from version 0.12 on, by the project itself; "new" in the tables means new in 0.14. **It is not an audit by an outside party, and the cryptography and TLS remain unaudited.** A review by the authors of a program finds the mistakes they can imagine.

Every check below is a program in this repository that anyone can run again. The continuous integration runs a short form of each.

| What | Tool | Size of the run |
|---|---|---|
| Raw memory in the standard library | `LYCHEE_INTERP=check` on every file of `tests/` | all suites, on Linux |
| The checking mode itself | `tests/tools/memory_check.lych` | 28 planted bugs, all caught |
| Machine code routines | `tests/tools/stub_bounds.py` | 37 routines, each buffer against a closed page |
| Parsers | `tests/tools/fuzz_parsers.lych`, `tests/tools/fuzz_tls.py` | 33 parsers, 300 to 32,000 damaged inputs each, and 400 damaged handshakes |
| TLS 1.3 server | `tests/tls_server.lych`, `tests/tools/tls_check.py --check` | 6,000 damaged hellos, 3,000 streams of random records, 400 damaged handshakes of OpenSSL; much longer runs by hand (below) |
| Certificates and TLS client | `tests/tools/tls_rules.py` | 270 cases, one rule each |
| Constant time | `tests/tools/constant_time.lych` | 16 uses of secrets, 11 planted leaks |
| Constant time of the machine code | `tests/tools/ct_trace.py`, once a week | every instruction and address of 10 operations, for 2 to 5 keys each |
| Arithmetic of the cryptography | `tests/tools/diff_crypto.py`, `diff_stubs.py` | against Python and the `cryptography` package |
| RSA | `tests/tools/diff_rsa.py`, `diff_rsa_checks.py`, both also with `--planted` | the machine code on random numbers and edges; whole signatures against `cryptography`, every bit changed, wrong paddings; that damaged code is noticed |
| RSA, written by a reviewer who had no part in the code | `tests/tools/diff_rsa_edges.py`, `diff_rsa_forged.py`, both also with planted errors or without the new instructions | operands worked back from the results where carries and corrections happen; forgeries for the exponent 3, hostile keys and certificates, keys damaged in memory |

## Limits of programs and packages: `allow` in lychee.mod

What they are for and what goes past them: [CAPABILITIES.md](CAPABILITIES.md#what-this-does-not-protect-from).

- **Two looks.** The compiler refuses what it knows to be too much. Its walk over the calls may miss something (a list that was changed after it was made, a function closed off in `own()` of `compiler/powers/doors.lych`), so in a program with limits every call of the library that takes a path, a host, a port, a program or a variable is compared again while it runs, whatever the compiler thought.
- **Where.** `compiler/load/limited.lych` replaces those calls in the text of the library by those of `std/limits.lych`. Left out are the system layer, the certificates of the system, `/proc/self`, recording, and the folder for uploads. A test holds every `__os_` function that the library uses against the table; a place that has gone from the text is an error of the build.
- **Paths** are compared after the system resolved them. What cannot be resolved is refused: a link to nothing, on Windows `\\?\`, shares of other machines unless a limit names one (asking for it would already connect), streams (`a:b`), devices (`nul`, `com1`), and names that end in a dot or a space and do not exist yet. Within limits links are neither moved nor copied.
- **Packages** have a copy of each function that they reach the system through, in which their number stands. Nothing is passed along or kept per thread, so no call can lose it.
- **Time and memory** are watched by a thread that no code of the program can reach, and by the system: the limit of the process or of its job.
- **Known gaps:** a link changed between the look and the use, hard links, the addresses behind a name, the PATH under which a program is found.

## Raw memory

User code has no pointers and every index is checked. The standard library reaches memory through intrinsics (`__ld`, `__st`, `__copy` and others) that nothing checks in a native program, so a mistake there breaks the promise for everybody.

- **Where it is.** These files of `std/` use raw memory or `extern`: app_wires, bus_chip, bus_linux, compress, compress_deflate, compress_formats, compress_inflate, compress_sums, crypto, crypto_aes, crypto_bignum, crypto_chacha, crypto_ecdsa, crypto_gcm, crypto_password, crypto_rsa, crypto_rsa_sign, crypto_sha512, crypto_sign, crypto_x25519, csv_read, db_again, db_aside, db_compact, db_found, db_holds, db_log, db_pages, db_request, db_rows, db_scan, db_search, db_share, db_spill, db_tables, db_tree, fourier, fourier_run, fs, fs_tree, hash, heap, host, http, http_acme, http_client, http_conn, http_gzip, http_loop, http_open, http_pieces, http_seats, http_serve, http_stream, http_tls, http_upload, js, json_text, linalg, linalg_deflate, linalg_divide, linalg_divide_svd, linalg_eig, linalg_eigen, linalg_expm, linalg_house, linalg_loops, linalg_qr, linalg_schur, linalg_solve, linalg_svd, linalg_waves, log, log_metrics, net, net_conn, net_served, net_udp, pack, postgres, postgres_pool, prelude, prelude_berths, prelude_c, prelude_channels, prelude_copies, prelude_cuts, prelude_cycles, prelude_cycles_groups, prelude_cycles_objects, prelude_cycles_search, prelude_find, prelude_format, prelude_heap, prelude_keys, prelude_lists, prelude_longer, prelude_maps, prelude_order, prelude_ranges, prelude_show, prelude_sort, prelude_system, prelude_text, prelude_threads, prelude_trace, proc_open, profile, serial_macos, serial_windows, sparse_solve, stats_sums, tls12, tls13, tls13_handshake, tls13_records, tls_client, tls_own, tls_trust, tls_windows, tls_windows_shared, ui_wires, web_many, wire, wire_line, wire_serve, ws, ws_held, ws_receive, ws_send, zip_read and zip_write. Of the system layers: os_lib, os_linux, os_linux_clib, os_linux_dirs, os_linux_files, os_linux_lib, os_linux_net, os_linux_proc, os_linux_run, os_wasm, os_wasm_files, os_wasm_threads, os_windows, os_windows_dirs, os_windows_files, os_windows_lib, os_windows_net, os_windows_proc and os_windows_run; os_linux_arm64 (only for ARM64, which the checking mode does not run: the simulator of tests/tools/arm.py stops at pages that are not there or protected); os_macos, os_macos_calls, os_macos_lib, os_macos_net, os_macos_profile and os_macos_proc (only for macOS; the checking mode does not run them); os_linux_profile and os_windows_profile (only in programs that `lychee profile` runs); os_linux_record (only in programs built with `--record`; the file that it writes holds what the program read, see [RECORDING.md](RECORDING.md)). Of the layer for microcontrollers: chip_spi, os_chip, os_chip_c3, os_chip_heap, os_chip_math, os_chip_s3, os_chip_text and os_chip_trap, which the checking mode below does not run (the simulator of the chip stops at addresses outside of memory and at odd ones, not at the end of a block). A unit test (`raw_memory_stays_in_known_files` in `src/main.rs`) fails when another file starts to.
- **The checking mode.** The interpreter with `LYCHEE_INTERP=check` looks up every load, store, copy, fill, reference count and system call buffer in a map of what may be touched, byte by byte. Blocks have exactly the size asked for, are surrounded by unusable bytes, and stay unusable after they are freed. List literals keep the rounded size that the compiler gives them. The two functions that read whole words around the last bytes of a text are known to it by name and held to the bytes they were asked for. It runs the optimized form of the program, so an index check removed by mistake would show too. [PLAYGROUND.md](PLAYGROUND.md#checking-memory) describes it.
- **Found by the suites:** nothing in version 0.12. After the header of a block became one word, two places that still read the old size: the list of started threads could be written past its end. **Found by fuzzing under it, and by reading:** a damaged database file could make lookups read past a page, and ciphers read past a key or a nonce that was too short. Both are fixed: every slot, cell, key and value of a page is checked before use, and a wrong length stops the program with a message.
- **Machine code.** The routines for AES, AES-GCM, GHASH, SHA-2, ChaCha20, Poly1305, X25519, modular arithmetic and matrices do not run in the interpreter. They were run with every buffer placed right before and right after a page that cannot be touched, for 39 lengths. Nothing was found.

## Parsers

Each case takes a valid input and changes one to eight places: bytes, bits, pieces cut out, repeated or inserted, large numbers, tokens of the format. A parser may refuse the input. It may not stop with a runtime error, touch memory that is not its own, take long, or give a result it cannot read back itself.

| Input | Functions | Found |
|---|---|---|
| Answers of language models, in pieces | std/ai | nothing |
| JSON, typed JSON, forms, queries, cookies | std/json, std/url, std/web | nothing |
| Packed data (gzip, zlib, deflate), whole and in pieces | std/compress | nothing |
| Zip archives | std/zip | nothing |
| PNG and JPEG images, TrueType fonts | std/pdf | before its first release: 30 KB of a PNG took 1 GB, a font that names one table 65,000 times 90 seconds, 120 KB of a letter that no font has 10 seconds, and a margin that is no number stopped the program. There is a limit now, `Pdf.image_max`, and an image that is not interlaced is read in about 40 MB beside what it leaves in the document. That can be 200 times its file (62 KB left 13.7 MB), so `Pdf.images_max` limits all images of a document together, to 200 MB when it is not set: fifteen such images then took 650 MB at the peak and 34 seconds |
| URL, CSV, base64, hex, numbers, dates | std/url, std/csv, std/encoding, std/time | nothing |
| Templates, regular expressions | std/template, std/regex | the parsers: nothing. Before 0.52.1 the place of a value was guessed wrong in some templates; now what is not certain is refused, and the pages of more than 25,000 random templates with hostile values were compared with those of harmless ones in an HTML parser of others, and their scripts run; the time stays in line with the text, for every pattern and all matches (`regex_linear.py`) |
| HTTP requests in pieces of any size, multipart forms | the server of std/http | header lines accepted that other programs read in another way (below) |
| HTTP answers in pieces against the same answer whole, server-sent events, reads of a connection | std/http, std/net | nothing |
| HTTP answers, chunked bodies | the client of std/http | a chunk longer than its size, bytes after an answer, headers without an end (below) |
| WebSocket frames | std/ws | nothing |
| Messages, greetings, lines and types of std/wire | std/wire | a caller that ignored the room it had could make a server hold up to 2,049 messages of 16 MB for one stream; room is counted by the receiver now. The count was then read back wrongly, so a stream in a later parameter had no limit after its first 32 KB. And 40 connections with large streams made a server with the defaults hold 9.7 GB; there is a limit for each connection and for all (tests/wire_held.lych). All before the first release |
| The greeting, calls and answers of std/app, its accounts and sessions | std/app | the row of a session was known by its number alone, so a page that stayed open after signing out could have gone on under the next session with that number; it is compared with the secret of the session now (tests/tools/app_many.lych). A page asked who is signed in and then opened its connection; had somebody else signed in between the two, the calls of the first would have run for the second. The greeting names the user now. A second review found: a live question could run a function that writes, outside a transaction, again and again (std/db refuses writes in it now); `.lyc%68` gave the source of the page; a removed user could go on with an open page; a call could be made twice after ten minutes; errors of the library showed paths; 300 pages that read nothing took 1.2 GB (now 150 MB). A third one found: a sign-in with the old password that was being checked while the password changed began a session after it (the session is made in a transaction now that compares the password again, and so is the change); a call could still run twice after two breaks; a refused change could be done later from another page. Before the first release |
| Database file and its log | std/db | reads past a page, trees and chains that go in circles, lengths that ask for all the memory |
| PEM, certificates, signatures, stored password hashes | std/x509, std/crypto | two PEM marks that share their dashes ended the program; for certificates see the rules below |
| TLS records, the ClientHello, Finished, KeyUpdate and tickets that a client sends | std/tls13, the https server | nothing |
| TLS records, the ServerHello, encrypted messages | std/tls_own | messages cut short ended in a runtime error instead of a failed connection |

A damaged database is a runtime error that names the file and closes the database. Under `http_serve` that ends one request and not the program.

HTTP on both sides now follows RFC 9112 where programs in a chain could disagree about where a message ends. The server refuses a space before the colon, folded lines, CR or LF alone, zero bytes, and lines without a name. The client checks the end of every chunk, takes a length only as digits, limits the headers of an answer to 1 MB, does not use a connection again when more came than the answer, and refuses a URL, a method or a header with a line break in it. Templates, sessions, CSRF and paths of static files have their own attack cases in `tests/`.

## Removing directories

`delete_tree` refuses a root, `""`, `.`, `..`, a path that ends in one of them and a link, and removes links in the tree without following them. On Linux each name is looked up in a directory that is already open (`openat` with `O_NOFOLLOW`, `unlinkat`), so a link that somebody puts in the place of a directory while it runs leads nowhere. On Windows each directory on the way is held open, so it cannot be moved away; what is not closed there is an empty directory that somebody who may write to it turns into a junction at that moment. `copy_dir` replaces a link that stands where a file goes, and does not write through it. `unzip` makes its directories without `make_dir`, which takes a link to a directory for one. The cases are in `tests/fs.lych`.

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

`std/tls_own.lych`, with the handshake in `std/tls_client.lych`. Each line has one or more cases in `tls_rules.py`, with the alert that the client has to send.

| Rule | State |
|---|---|
| Record sizes, types and versions; no empty handshake records; padding (5.1, 5.2, 5.4) | checked; the exact limits are new |
| `change_cipher_spec`: one byte 1, only during the handshake, never encrypted (5) | checked, new |
| No message across a change of keys (5.1) | checked, new |
| No other record between the pieces of a handshake message (5.1) | checked, new |
| ServerHello: legacy version, echo of the session id, compression, cipher offered, no extension that was not asked for, none twice (4.1.3, 4.2) | checked; the cipher was before, the rest is new |
| Downgrade (4.1.3) | a ServerHello of TLS 1.2 goes on by the rules below; with either mark of a downgrade in its random it is refused |
| Key share: the group asked for, its length, no result of zeros, a point on the curve for P-256 (4.2.8, 4.2.8.2, 7.4.2) | checked |
| HelloRetryRequest (4.1.4, 4.2.2) | followed once, for P-256, P-384 or to repeat a cookie; one that asks for anything else, or changes nothing, is refused, and the cipher stays |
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
| 0-RTT, resumption, client certificates | not offered |

## TLS 1.2 client: RFC 5246

`std/tls12.lych`, on Linux, and on Windows for hosts of `net_trust`, for servers that answer a hello for 1.3 and 1.2 with 1.2. The certificate checks are the same code as for 1.3. Cases in `tls_rules.py`, whose names begin with `1.2:`.

| Rule | State |
|---|---|
| Ciphers | only ECDHE with AES-128-GCM, AES-256-GCM or ChaCha20-Poly1305 (RFC 5289, 7905). No CBC, no RSA key exchange, no compression |
| Key exchange (RFC 8422) | X25519, P-256, P-384; a new key each time; points uncompressed and on the curve, no result of zeros |
| ServerKeyExchange | signed over both randoms, by the key of the certificate, whose kind fits the cipher, with SHA-256 or longer. PKCS #1 v1.5 is accepted here |
| Secure renegotiation (RFC 5746) | required: without it a client cannot know whether somebody spoke before it on the connection |
| Renegotiation | none: a HelloRequest ends the connection with `no_renegotiation` |
| Extended master secret (RFC 7627) | offered, and used when the server knows it. Not required: the attacks that it prevents need resumption, renegotiation or a binding to the connection, and there is none of them here |
| Resumption and tickets | not offered; our session id coming back is refused |
| `change_cipher_spec` (7.1) | one, at its one place between two messages, else refused (CVE-2014-0224) |
| The only order of messages there is, each once | checked |
| Finished, in both directions, compared in constant time | checked; nothing of the program is sent before |
| Records | the version agreed on, the limits of length, the number of the record under the tag; the connection ends after 2^32 records, since there are no new keys |
| `server_name` warning (RFC 6066) | accepted once, as old servers send it |

- **Against others:** every cipher with every curve and RSA, P-256 and P-384 keys against `openssl s_server` (`tests/tls.lych`); `net_check.py` cuts the handshake after every byte and changes a bit of every byte in both directions, against OpenSSL, for 1.3 too. SChannel's server was tried by hand (AES-256-GCM, P-384, three kinds of key).
- `fuzz_tls.py` damages the messages of a server of 1.2 as well.

## TLS 1.3 server: RFC 8446

`std/tls13.lych`, behind `http_tls` and `net_tls_accept`, on both systems. Each line has cases in `tests/tls_server.lych`, whose client is written there and checks what the server sends, with the alert of each refusal.

| Rule | State |
|---|---|
| Record sizes, types and versions; no empty handshake records; padding (5.1, 5.2, 5.4) | checked |
| `change_cipher_spec`: one byte 1, only between the ClientHello and Finished (5) | checked |
| No message across a change of keys, nothing between the pieces of a message (5.1) | checked |
| ClientHello: every length, no extension twice, compression, the pre-shared key last (4.1.2, 4.2) | checked |
| Only TLS 1.3 (4.2.1) | others get `protocol_version`; there is no older version to be talked down to |
| Missing `supported_groups`, `key_share`, `signature_algorithms` or `psk_key_exchange_modes` (9.2) | refused |
| Key share: length, one per group, only for groups in the list; no result of zeros (X25519); a point in the uncompressed form, with coordinates below p and on the curve (P-256), before the key of the server is used (4.2.8, 4.2.8.2, 7.4.2) | checked. A new key for each connection |
| HelloRetryRequest, once, with the hash of the first hello in the transcript (4.1.4, 4.4.1) | done; the second hello must have the key and the same cipher, and other differences from the first are not looked for |
| ALPN without `http/1.1` (RFC 7301) | refused |
| Client's Finished, compared in constant time (4.4.4) | checked |
| Early data (4.2.10) | never accepted; at most 64 KB of it are dropped |
| Resumption: only with a new key exchange, tickets sealed with a key of this process, 12 hours at most, for the same site; the binder in constant time (4.2.11, 4.6.1) | done. A ticket can be used more than once, which only links the connections, since there is no early data |
| KeyUpdate in both directions, whole and alone in its record (4.6.3) | done |
| New keys before the limit of AES-GCM (5.5) | after 2^23 records |
| Records without data | 32 in a row end the connection |
| `close_notify` in both directions (6.1) | sent; a client that ends without it is treated as one that ended |
| Certificate and key: that they belong together, key usage, dates | checked when they are loaded; an expired one gives a warning |
| Time for a handshake | 30 seconds, whether the client is silent or sends a byte now and then |

- **Raw memory.** The suite ran whole under the checking mode, 300 damaged hellos and 150 streams in CI and 6,000 and 3,000 by hand. `tls_check.py --check` puts a server in that mode behind real sockets, where OpenSSL's handshakes and requests arrive cut, changed, repeated and out of order: 100 handshakes in CI, 5,000 by hand, and as many streams of random bytes. Nothing was found. A reading past the end of a record, planted by hand, stopped both.
- **An error in the code of a handshake** ends that connection with `internal_error` and a line in the log, not the server. None was seen.
- **Against other clients:** OpenSSL, SChannel through curl, Python's ssl and Lychee's own.
- **Not done:** tests with tlsfuzzer or BoringSSL's runner, attacks on the timing of a whole handshake over a network, and an outside review.

## Connections of programs: std/net and `wss://`

| What | State |
|---|---|
| The certificate of the server | always checked, for the name that the program gives; there is no way around it. `net_trust` replaces the authorities of one host with the ones of a PEM text. On Windows such a host does not go through SChannel but through the client of the sections above |
| Words put before the TLS handshake (STARTTLS) | refused when they were received already; words that come later are no TLS record and end the handshake |
| `net_tls_accept` | its handshake has one time limit however the client sends, gives all its memory back when it fails, and its errors hold nothing of the key. No tickets, so nothing is kept between connections (`tests/net_tls.lych`). It is new in 0.51. A second reader within the project found no fault in its memory or its time, and one at the end: the last word was lost when the socket was full, now repaired |
| An end without `close_notify` | an error, at every byte of a session (`net_check.py`) |
| Time: a peer that sends or takes a byte now and then, also inside a TLS handshake or a record | ends with the limit of the call. 16 KB of data give a second more |
| Lengths: a line of 64 KB, headers of 1 MB, an event of 16 MB; an announced length takes no memory | checked |
| A connection in two threads | one has it, the other gets an error, by one atomic number for each use |
| After the handshake of `wss://`: tickets are dropped, also in pieces, new keys followed, anything else ends the connection | checked on Linux with 13 cases and 60 damaged streams, in the checking mode; Windows leaves this to SChannel but for hosts of `net_trust` |

The checking mode ran `tests/net.lych` and `net_check.py` whole but for its speed and time parts.

## PostgreSQL: std/postgres

| What | State |
|---|---|
| Values in SQL | sent beside it, as parameters; SQL that is no literal of the program stops it, unless `pg_raw` says that it is meant. One statement for each call, but for `pg_script` |
| Signing in | SCRAM-SHA-256, over TLS bound to the certificate when the server can; the proof of the server is required. MD5, clear passwords and servers that ask nothing can be allowed or refused in the URL; the first two are refused by default |
| TLS | on by default for other machines, the certificate always checked; the modes of libpq that check nothing do not exist. Text that comes before TLS is not shown, and more of it behind the server's yes is refused |
| The password | in no error message, and not shown when a `Pg` is printed. It stays in memory |
| Messages of a hostile server | lengths checked against the message, 1 GB at most for an answer, 64 KB each before we are in; 2,000,000 rounds of SCRAM at most; control characters taken out of errors |
| A connection after an error | used again only when the server has said that it is ready and nothing is left to read |
| Text of a column for a list or struct field | must be one JSON value, so that it cannot bring further fields |
| The order of messages | checked: an answer ends only after its statement was parsed, bound and finished, and the settings after each of them. A "ready" that came too early was taken for the end once, and each later answer then went to the next question (found by the damaged conversations on a slow machine). A whole answer that a hostile server adds later, when nothing was asked, is noticed only if it is there before the next question |
| Cut after every byte, 600 damaged conversations | an error or the right answer; no answer went to another question |

The checking mode ran `tests/postgres.lych` and `pg_check.py --check` whole, with a real server.

## The database: std/db

A database is where a fault does the most harm, and here there were some. **Version 0.26.0, the first in which threads share a database, could damage it**: after a write that `db_snapshot` rightly refused, a program that went on gave its turn back with old values, and later commits could overwrite others. The tests of that version had not let a program go on after such an error. 0.26.1 repaired it the same day. Looking for more of the kind, 0.27.1 repaired what happened when the system itself refuses something; one of those faults, commits lost when the log could not be read after a crash, was older than 0.26.

| What | How it is tested now |
|---|---|
| A crash or a power cut at any moment | `db_power.py` loses any part of what was not synced; `db_threads.py --kill` ends a program with several threads |
| Threads beside each other | `db_threads.py`: random schedules, each state compared with a model, and protections taken out to see that this is found |
| An error of the system, or in the program, at each step | `db_threads.py --errors`: the n-th call fails, for each n, and the threads go on |
| Requests of a site beside each other | `web_threads.py`: random requests, each compared with a model that runs them one by one, with kills, errors and a disk that is full or refuses; each protection taken out once. `web_beside.py` and `compiler/beside_tests.lych`: sites that the compiler has to keep on one thread |
| Who still holds a channel | `channels_poison.py`: a freed channel is filled with a pattern and never used again, and each use looks for it, under the suites and storms with threads; a reference let go of twice is found. `site_memory.lych`: a site after a million requests |
| A damaged file | refused with an error that names it; `db_check` says what is wrong in one |

Not tested: disks that say a sync is done when it is not.

## Language models: std/ai

| What | State |
|---|---|
| What a model asks for | a tool gets only a struct that was read from the arguments and checked; `allow` sees the arguments as written anew from that struct, so a field given twice or an unknown one hides nothing. No tool exists that the program has not listed |
| Text that leads the model | cannot be prevented by a library. The page of the module and the example say so and keep the tools to what a stranger might do |
| The key | in one header, of requests to the address of the program only; not in errors (also when the provider repeats it), not shown when an `Ai` is printed. It stays in memory |
| Where requests go | redirects are not followed; plain http only to this machine; certificates always checked |
| Answers of a hostile provider | 64 MB and 256 parts at most, counts outside of their range left out, control characters taken out of errors; a time limit for the whole, however slowly bytes come |
| Cut after every byte, in both forms | an error, or the whole answer; no call of a cut answer runs |

The parsers of pieces are the target `ai` of `fuzz_parsers.lych`; the checking mode ran `tests/ai.lych` whole and `ai_check.py --check`. No real provider was asked.

## Mail: std/mail

| What | State |
|---|---|
| Headers and commands from outside | line breaks and control characters in addresses, names, subjects, headers, names and types of files are refused; a command is looked at once more before it is sent |
| Ends of a message | only CR LF ends a line, whatever the text had, and dots are doubled, so no text ends the message early for any server |
| Recipients | one address for each text given; `bcc` only in the envelope |
| TLS | always, with the certificate checked, but for `tls=off` with a server on this machine. No STARTTLS offered, or more words behind its yes: nothing is sent. What the server said before is asked again, and its text not shown |
| The password | only sent over TLS; in no error, also when the server says it back as it is or in base64; not shown when a `Mailer` is printed |
| Answers of a hostile server | 2,000 bytes for a line, 100 lines, one time limit for the whole answer however it trickles; control characters taken out of errors |
| A connection that broke | the message is tried again by itself only when the server had said nothing about it |
| DKIM | rsa-sha256; `from` and other headers are named once more than they are there, so that none can be added. The signature is checked before it is used, as for PSS |

None of its files uses raw memory. `mail_check.py --check` ran in the checking mode, and `fuzz_parsers.lych` has the target `mail`.

## Signing in with others: std/oauth

| What | State |
|---|---|
| The way back (RFC 6749, 7636, 9207, 9700): `state` for this browser, provider and address, once; PKCE S256; `nonce`; the provider's name | checked, each with cases in `oauth_check.py`: answers used again, also with the old cookie, of another browser, another tab, another provider |
| ID tokens (OpenID Connect Core 3.1.3.7, RFC 8725): algorithm by a list of ours, key, `iss`, `aud`, `azp`, `exp`, `iat`, `nbf`, `nonce`, `sub`, `at_hash` | checked; 46 false tokens, among them `none`, HMAC with the public key, a key inside the token |
| The provider's addresses | https, given by a document whose name is the one that was asked; no redirects; 10 seconds and 512 KB |
| Keys: 2048 bits or more, on the curve, for signing; at most 100, fetched early at most every 30 seconds | checked |
| Open redirects | only paths of the site. Found on the way: `web_redirect` let `/<tab>/evil.example` through, which browsers read as another site; repaired |
| Mailboxes that the provider has not checked | not shown to the program |
| Passkeys (WebAuthn 7.1 and 7.2): question, origin, site, person recognized, signature, account, count | checked; attestation is ignored. CBOR with definite lengths, 8 levels, no tags; 400 damaged answers |

Not done: a run against a real provider, the conformance suite of the OpenID Foundation, back-channel logout.

## Certificates by themselves: RFC 8555

`std/http_acme.lych`, behind `http_tls_auto`. Everything that the authority sends is treated as hostile, although it comes over https with a checked certificate. `tests/acme.lych` runs it against an authority of its own (`tests/tools/acme_ca.lych`) that is strict about nonces, signatures, addresses, requests and the order of steps, and that has 30 ways to answer wrongly.

| What | State |
|---|---|
| Answers: at most 1 MB and 60 seconds each, 5 minutes for each decision; redirects not followed; only https | checked |
| Nonces, tokens: only the letters of base64url, so that nothing can be added to a header, a path or JSON | checked |
| The key authorization is given on port 80 for the token of now only, and for names of this site only | checked |
| The certificate: for our new key, all names, valid now, at most 10, each signed by the next; only certificates are kept of what was sent | checked |
| A runtime error while reading an answer | ends the attempt, not the program |
| Keys: of the account and of the certificate never the same; a new one for each certificate | done |
| Files: readable by the user only from the first byte (Linux), whole or not at all; the old certificate stays until then | done |
| Pauses after failures, also over a restart; `Retry-After`, a week at most | done |
| Damaged answers: 600 attempts with changed, cut and repeated bytes, natively, and the suite under the checking mode | nothing found |
| Terms of service | the program has to say that the owner agrees; there is no default |

Not done: a run against Let's Encrypt itself or its test server Pebble, which this project's tests may not reach; the address that each site is asked for (`ca`) is trusted to name the account; revocation; certificates for the trying-out side are only told apart by their folder.

## Constant time

Under the checking mode a program can mark bytes as secret. The interpreter follows everything computed from them, through registers and memory, and stops the program when a secret decides a branch, an address, the length of a copy, or the operands of a division.

- **Clean:** SHA-256, SHA-384, SHA-512, HMAC, HKDF, PBKDF2, ChaCha20, Poly1305, both AEAD ciphers, X25519, the steps of ECDSA signatures and of ECDH that see the key or the nonce, the comparisons `same_bytes` and `same_text`, and the key schedule and records of TLS on both sides.
- **Changed to get there:** AES without the AES instructions, and its key schedule always, read tables at addresses that depend on the key. AES now runs on bits and GHASH on multiplications. On processors without the AES instructions that takes AES-128-GCM from about 64 to 38 MB/s; with them nothing changes. The last step of Poly1305 had a branch.
- **ECDSA signatures** take their nonce from the key and the message (RFC 6979), so a weak random generator cannot give the key away. The arithmetic modulo a number had branches in the form that the interpreter runs; it has none now. The inverses modulo the prime and the order of P-256 come from a fixed number of division steps (`std/crypto_inverse.lych`), every choice in them made with masks.
- **RSA signatures** are made by the two primes, one after the other, with exponents read four bits at a time and every table entry read for each. The products, the general one and the one with `mulx`, `adcx` and `adox`, subtract the modulus at their end always, and choose with conditional moves. They need only one factor below the prime, so the halves of a message go in as they are. Every signature is checked before it is used, against faults. Loading a key is not in constant time.
- **Not for secrets:** the checks of RSA and ECDSA signatures, which handle public numbers only. The check of RSA enters Montgomery's form by a long division (`__rsa_enter_hw`) whose time depends on the signature and the modulus; signing never calls it. scrypt reads memory by the password, by design (RFC 7914).
- **Machine code:** the routines were read. Their branches are loops over public lengths, and the one over the bits of X25519 has a fixed count. `ct_trace.py` runs the finished program one instruction at a time and compares the addresses of all instructions and of all memory for different keys: a P-256 signature (about 400,000 addresses), a P-384 signature (2,290,000), the part of an RSA signature that sees the key (with exponents cut to 16 digits), a public key, ECDH on P-256, X25519, HMAC, AES-GCM and ChaCha20-Poly1305 are the same for every key, the smallest and the largest included.
- **Tables of a base point** (X25519 after the fourth public value of a program, P-256 signatures): each digit of the secret reads every entry of its row and picks one with masks; its sign works by masks too. A digit of 0 costs what any other does.
- **Tags and texts:** the machine code decrypts and hashes in the same pass, so the text exists before the tag is compared. A message whose tag does not match is wiped and never returned, and a TLS connection ends there.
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
- Secrets left in freed memory. The keys of a connection of the https server are wiped when it ends, and the numbers of a signature after it; copies in lists of the key schedule, and the keys of the client, are not.
- Known attacks as packaged by others (tlsfuzzer, Wycheproof, x509-limbo): the tests here are the project's own.
- Resource limits of the client: an answer without an end is read until the memory is full.
