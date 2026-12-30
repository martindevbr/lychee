# std/tls13

The TLS 1.3 server behind `http_tls` ([HTTPS server](../REFERENCE.md#https-server)) and `net_tls_accept` ([std/net](net.md#a-tls-server)), the same code on Windows and Linux. They import it; programs do not need to. Connections of `net_tls_accept` get no session tickets, and ALPN is passed over. **It has not been audited.**

| | |
|---|---|
| Key exchange | X25519 or P-256. X25519 when the client sent keys for both, P-256 when it sent one for that alone, as the TLS of Windows Server 2025 does; a HelloRetryRequest, for X25519 if the client has it, when it sent neither (Windows Server 2022) |
| Ciphers | TLS_AES_128_GCM_SHA256, TLS_CHACHA20_POLY1305_SHA256. ChaCha20 when the client puts it first or the processor has no AES instructions |
| Certificates | ECDSA P-256 with SHA-256, P-384 with SHA-384, RSA of 2048 to 4096 bits with PSS and SHA-256 |
| Extensions | SNI, ALPN (`http/1.1`), session tickets, KeyUpdate in both directions |
| Refused with an alert | TLS 1.2 and older (`protocol_version`), no common cipher, group or signature (`handshake_failure`), ALPN without `http/1.1`, everything malformed |
| Not supported | TLS_AES_256_GCM_SHA384, P-384 and post-quantum key exchange, early data (dropped when a client sends it), client certificates, OCSP stapling, certificate compression |

**Sessions.** After a handshake the client gets a ticket, good for 12 hours, with which it connects again without certificate and signature but always with a new key exchange, so a stolen ticket key does not open recorded connections. The ticket key is random, lives only in the memory of the process and changes every 12 hours; after a restart, or at another server of the same site, a client makes a full handshake.

**Structure.** The code never waits for a socket: std/http gives it the bytes that arrive and sends what it wants sent. A connection is one block of shared memory with keys, record numbers and buffers, about 5 KB while idle and 33 KB once large records came, so a WebSocket thread can take it over. An error in the code of a handshake is caught, ends that connection with `internal_error` and is logged as `https: error in a handshake`. A server that never calls `http_tls` does not carry this code: its executable is the same size as before.

**Limits.** A handshake has the 30 seconds of a request, then the connection closes. A connection over `http_max_conns` is closed without the 503 of plain http, which would cost a handshake. Records above 16 KB, 32 records in a row without data, and a ClientHello above 64 KB end the connection. The server changes its key after 8 million records.

`tls_certificate(cert, key)`, `tls_server()`, `tls_feed(s, bytes)`, `tls_reply(s, data)` and `tls_free(s)` run a connection in memory, for tests. `tls_reload()` looks for renewed certificate files at once.

**Tests.** [tests/crypto.lych](../../tests/crypto.lych) has the signatures of RFC 6979. [tests/tls_server.lych](../../tests/tls_server.lych) has a client of its own that checks what the server sends, and the alert for each kind of wrong message, 6,000 damaged ClientHellos and 3,000 streams of random and wrongly placed records. [tests/tools/tls_check.py](../../tests/tools/tls_check.py) uses sockets and other people's clients: Python's ssl, curl, `openssl s_client`, SChannel without X25519, Lychee's client; then 400 handshakes of OpenSSL with the bytes cut, changed, repeated or reordered on the way, floods, 300 clients that stop half way, renewed certificates and the stop. [ws_frames.py](../../tests/tools/ws_frames.py) and [http_limits.py](../../tests/tools/http_limits.py) run whole over https with `--tls`.
