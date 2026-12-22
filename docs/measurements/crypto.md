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

| Linux, local server | Lychee before | Lychee | Python 3.13 (OpenSSL 3.5) |
|---|---|---|---|
| New connection and TLS 1.3 handshake per request, P-256 server key | 5.6 ms | 0.95 ms | 1.5 ms |
| The same with an RSA 2048 server key | 4.5 ms | 1.4 ms | 1.9 to 3 ms |
| The same with a P-384 server key | 9.2 ms | 1.3 ms | 2.0 ms |
| 20 MB download, ChaCha20-Poly1305 | not measured | 220 to 270 MB/s | 360 to 470 MB/s |
| 20 MB download, AES-128-GCM | not measured | 240 to 320 MB/s | 430 to 520 MB/s |

Desktop with a Ryzen 5 5600GT, 21 December 2026, median of three runs of 200 requests in turns, the server limited to X25519 (`-groups X25519`) so that both clients do the same key exchange: without that, OpenSSL 3.5 adds ML-KEM. The time is that of a whole request and includes the server's part and, for Python, its interpreter, so it does not say that the cryptography is faster than OpenSSL's: the next table does not. "Before" is the version without the work on public keys described below.

The primitives alone ([crypto.lych](../bench/crypto.lych), [crypto.py](../bench/crypto.py)), the first four on 16 KB messages, same machine and day, WSL 2, median of three:

| | Lychee before | Lychee | OpenSSL 3.5 (`openssl speed`) | OpenSSL from Python |
|---|---|---|---|---|
| ChaCha20-Poly1305 | the same | 1,950 MB/s | 2,990 MB/s | 1,530 MB/s |
| AES-128-GCM | the same | 3,230 MB/s | 5,440 MB/s | 2,620 MB/s |
| SHA-256 | the same | 2,090 MB/s | 2,130 MB/s | 2,000 MB/s |
| SHA-384 | 155 to 260 MB/s | 666 MB/s | 550 MB/s (busy machine) | 800 to 960 MB/s |
| X25519, one product | 0.8 ms | 0.047 ms | 0.027 ms | 0.030 ms |
| ECDSA P-256, one check | 1.9 ms | 0.085 ms | 0.052 ms | 0.068 ms |
| ECDSA P-384, one check | 4.9 ms | 0.29 ms | 0.47 ms | 0.55 ms |
| RSA 2048, one check | 0.23 ms | 0.057 ms | 0.014 ms | 0.021 ms |

`openssl speed` calls the cipher in a loop with the key already set up; the Lychee and Python figures include the key setup, the additional data and a new buffer for each message. Other programs were running, so figures move by a fifth from run to run.

The ciphers and hashes use the AES, PCLMULQDQ, SHA and AVX2 instructions, and the public-key part and SHA-512 use plain 64-bit code with `mul` and `adc`, all through machine code made by [tools/gen_stubs.py](../../tools/gen_stubs.py). A check of an ECDSA signature on P-256 takes about 3,700 products of 4 limbs. The code for P-256 and X25519 is still 1.6 to 1.7 times slower than OpenSSL's, which uses the `mulx`, `adcx` and `adox` instructions of newer processors and a large table of the base point; RSA is 4 times slower, as it has no squaring of its own and sets up the modulus for every check.
