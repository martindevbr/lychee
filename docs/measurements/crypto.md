# HTTPS and cryptography

## The server

`http_tls` with `http_serve` ([tls_server.lych](../../tests/tools/tls_server.lych)) against nginx 1.26 with OpenSSL 3.5, both with TLS 1.3, X25519, TLS_AES_128_GCM_SHA256 and the same P-256 certificate, by [run_linux.sh](../bench/https/run_linux.sh): the server on one core with two threads, six `ab` or four `curl` on the other processors. Median of three rounds in turns, and in brackets the processor time of the server for each.

| Linux (WSL 2) | Lychee | nginx |
|---|---|---|
| New connections with a full handshake and a request of 5 bytes | 6,150 per s (321 us) | 3,750 per s (518 us) |
| Requests on kept connections | 110,000 per s (18 us) | 69,000 per s (29 us) |
| A file of 200 MB to four clients | 2,000 MB/s (675 us per MB) | 940 MB/s (1,290 us per MB) |

Ryzen 5 5600GT, 21 December 2026, while other programs used half of the machine or more, so rounds differ by up to a factor of 1.7 and only the direction is certain. nginx does more for each request (its configuration, phases and logging hooks), and this says nothing about OpenSSL being slow: alone on one core, its P-256 signature takes 17 us against 41 here and its X25519 product 26 us against 43 (`openssl speed`).

On Windows, against Node's https module (OpenSSL 3, one process per processor), with six Python processes making connections as fast as they can ([handshakes.py](../bench/https/handshakes.py)), median of three rounds: 4,400 full and 6,500 resumed connections per second, against 2,800 and 3,800. The clients took most of the machine.

## The client

On Windows https goes through SChannel, the system's TLS, and costs what it costs any program there. On Linux it goes through the TLS 1.3 client written in Lychee, measured against `openssl s_server` on the same machine (WSL 2) with [docs/bench/tls_bench.sh](../bench/tls_bench.sh). Python uses OpenSSL with its assembly code.

With 0.20 on 22 December 2026, a desktop with a Ryzen 5 5600GT and nothing else running, medians of five rounds of 200 requests or one download, the server held to X25519 so that both clients do the same key exchange:

| Linux, `openssl s_server` | Lychee | Python 3.13 (OpenSSL 3.5) |
|---|---|---|
| New connection and TLS 1.3 handshake per request, P-256 server key | 0.78 ms | 1.27 ms |
| The same with an RSA 2048 server key | 1.25 ms | 1.7 to 1.8 ms |
| 20 MB download, ChaCha20-Poly1305 | 502 to 545 MB/s | 417 to 433 MB/s |
| 20 MB download, AES-128-GCM | 561 to 615 MB/s | 467 MB/s |

More than half of the 0.78 ms is the server. With a server in Lychee ([https/own.sh](../bench/https/own.sh)) a request on a new connection takes **0.49 ms**, the median of nine rounds of 1,000 between 0.478 and 0.503; the kernel counted one connection opened for each request, and nothing is remembered between them.

Before, on 21 December:

| Linux, local server | Lychee before | Lychee | Python 3.13 (OpenSSL 3.5) |
|---|---|---|---|
| New connection and TLS 1.3 handshake per request, P-256 server key | 5.6 ms | 0.95 ms | 1.5 ms |
| The same with an RSA 2048 server key | 4.5 ms | 1.4 ms | 1.9 to 3 ms |
| The same with a P-384 server key | 9.2 ms | 1.3 ms | 2.0 ms |
| 20 MB download, ChaCha20-Poly1305 | not measured | 220 to 270 MB/s | 360 to 470 MB/s |
| 20 MB download, AES-128-GCM | not measured | 240 to 320 MB/s | 430 to 520 MB/s |

Desktop with a Ryzen 5 5600GT, 21 December 2026, median of three runs of 200 requests in turns, the server limited to X25519 (`-groups X25519`) so that both clients do the same key exchange: without that, OpenSSL 3.5 adds ML-KEM. The time is that of a whole request and includes the server's part and, for Python, its interpreter, so it does not say that the cryptography is faster than OpenSSL's: the next table does not. "Before" is the version without the work on public keys described below.

The primitives alone, as they were before 0.20 ([crypto.lych](../bench/crypto.lych), [crypto.py](../bench/crypto.py)), the first four on 16 KB messages, same machine and day, WSL 2, median of three:

| | Lychee before | Lychee | OpenSSL 3.5 (`openssl speed`) | OpenSSL from Python |
|---|---|---|---|---|
| ChaCha20-Poly1305 | the same | 1,950 MB/s, now more: see below | 2,990 MB/s | 1,530 MB/s |
| AES-128-GCM | the same | 3,230 MB/s, now more: see below | 5,440 MB/s | 2,620 MB/s |
| SHA-256 | the same | 2,090 MB/s | 2,130 MB/s | 2,000 MB/s |
| SHA-384 | 155 to 260 MB/s | 666 MB/s | 550 MB/s (busy machine) | 800 to 960 MB/s |
| X25519, one product | 0.8 ms | 0.047 ms | 0.027 ms | 0.030 ms |
| ECDSA P-256, one check | 1.9 ms | 0.085 ms | 0.052 ms | 0.068 ms |
| ECDSA P-384, one check | 4.9 ms | 0.29 ms | 0.47 ms | 0.55 ms |
| RSA 2048, one check | 0.23 ms | 0.057 ms | 0.014 ms | 0.021 ms |

`openssl speed` calls the cipher in a loop with the key already set up; the Lychee and Python figures include the key setup, the additional data and a new buffer for each message. Other programs were running, so figures move by a fifth from run to run.

### The two ciphers, 22 December 2026

[ciphers.py](../bench/ciphers.py) encrypts messages of 16 KB with 13 bytes of additional data for 25 ms at a time, in turns with the same loop over OpenSSL 3.5.9, each held to one processor. OpenSSL has its key set up once and writes to one buffer; Lychee sets up the key and makes a new list for each message. These are 200 turns of each on Windows while eight other jobs used the machine, so the median says how it goes when the core is shared and the best turn how it goes alone. With less beside it, a run of 24 turns gave medians of 3,520 against 2,780 for ChaCha20-Poly1305 and 8,110 against 5,280 for AES-128-GCM.

Measured again with 0.35.0 on a machine with nothing else running, the medians are 3,801 MB/s for ChaCha20-Poly1305 against 2,992 for OpenSSL, and 9,240 for AES-128-GCM against 5,874 (Linux; 0.20 was within 1% of that, on Windows too). A request with a new handshake to a local OpenSSL server takes 0.70 ms, Python with OpenSSL 1.09 (medians of five times 200 in turns, P-256 key, X25519). The table is from a busy machine:

| MB/s (10^6 bytes) | Lychee 0.15 | Lychee now | OpenSSL |
|---|---|---|---|
| ChaCha20-Poly1305, median | 1,410 | 2,000 | 2,120 |
| ChaCha20-Poly1305, best turn | 1,800 | 3,340 | 2,650 |
| AES-128-GCM, median | 1,700 | 6,080 | 3,350 |
| AES-128-GCM, best turn | 2,490 | 7,960 | 4,940 |

What changed:

- **AES-GCM** takes 16 blocks per turn, two in each register (VAES and VPCLMULQDQ on 256 bits). The rounds of the cipher are mixed with the products of the hash, and the 16 products share one reduction. Processors without these instructions run the code from before. The key is now set up by machine code too: a message of 64 bytes takes 0.45 us and not 1.8.
- **ChaCha20-Poly1305** still makes 512 bytes of the cipher per turn in the vector registers, and hashes 512 bytes meanwhile in the integer ones, which costs 5% more than the cipher alone. Alone the hash takes four blocks side by side, three times as fast as before. A message of 64 bytes takes 0.45 us and not 1.2.
- When another program shares the core, ChaCha20-Poly1305 gains less, since it now uses nearly all that the core can start in a cycle.

A 200 MB file over https on Linux, from the server on one core with two threads to four `curl`: the processor time per MB went from about 1,025 to 710 us with AES-128-GCM and from 1,275 to 940 us with ChaCha20-Poly1305 (three rounds in turns). Most of what is left is the system's work on the sockets. The client on Linux now decrypts in place: two downloads of the 200 MB took 353 ms and not 398 (median of nine rounds in turns).

### Instructions

The ciphers and hashes use the AES, PCLMULQDQ, SHA and AVX2 instructions, and the public-key part and SHA-512 use plain 64-bit code with `mul` and `adc`, all through machine code made by [tools/gen_stubs.py](../../tools/gen_stubs.py). A check of an ECDSA signature on P-256 takes about 3,700 products of 4 limbs. That is the state of 0.17, in which the code for P-256 and X25519 was 1.6 to 1.7 times slower than OpenSSL's. Since 0.20 it uses the `mulx`, `adcx` and `adox` instructions where the processor has them, and a table of the base point; it was not compared with OpenSSL again, only as a whole handshake (above). RSA is 4 times slower, as it has no squaring of its own and sets up the modulus for every check.
