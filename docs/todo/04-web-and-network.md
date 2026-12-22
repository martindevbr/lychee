# 4. Web and network

## 4.1 Automatic certificates, and what else HTTPS servers lack (P2, M)

**In short:** `http_tls` serves HTTPS from certificate files, but the owner of the site has to get the files and renew them.

**What is missing:**
- certificates from Let's Encrypt, asked for and renewed by the server (ACME);
- RSA keys, P-256 and X25519MLKEM768 key exchange, AES-256-GCM, OCSP stapling.

## 4.2 `wss://` in the WebSocket client (P2, S)

**In short:** `ws_connect` opens only `ws://` addresses. Servers have both.

**Underneath:** the client needs the TLS client of `std/http_client` under its frames. Compression of messages goes with item 4.3.

## 4.3 Compression and HTTP/2 (P3, L)

**In short:** gzip makes pages smaller to send. HTTP/2 sends many requests over one connection.

**Underneath:**
- Deflate, compression and decompression, written in Lychee.
- HTTP/2 needs a binary framing layer and HPACK header compression. It is large, and HTTP/1.1 with keep-alive already serves most needs.

## 4.4 TLS 1.2 on Linux, revocation, missing intermediates (P2, M)

**In short:** some older servers speak only TLS 1.2, and those fail on Linux today.

**Underneath:** TLS 1.2 has a different handshake and key schedule. Supporting it safely means the ECDHE suites with AEAD ciphers only, no RSA key exchange and no CBC. Revocation (OCSP) and fetching missing intermediate certificates (AIA) are also absent. Windows does these through SChannel.

## 4.5 Plain TCP and UDP for programs (P2, S)

**In short:** sockets exist inside the standard library, but a program can only use them through HTTP. Writing a client for Redis, SMTP, MQTT or any custom protocol is not possible yet.

**Underneath:**
- A small public API: `tcp_connect(host, port) !Conn`, `read`, `write`, `close`, `tcp_listen`, and `udp_open`, `udp_send`, `udp_recv`.
- TLS on the same connection for protocols that need it.
- A server that listens on IPv6.

## 4.6 Package manager: removing, searching, mirrors (P3, M)

**In short:** `lychee add` and `lychee get` download, pin and check packages from git. What is around them is missing.

**What is missing:** `lychee remove` and pruning of packages no longer needed, a registry or search, mirrors. Every concept costs model tokens, so each has to earn its place. The rules and their reasons are in [the reference](../REFERENCE.md#packages) and [the research notes](../research/07-modules-and-packages.md).
