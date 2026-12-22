# 4. Web and network

## 4.1 HTTPS server (P1, L)

**Done** (0.14), except automatic certificates (ACME). Also open: an outside audit, RSA keys, P-256 and X25519MLKEM768 key exchange, AES-256-GCM, OCSP stapling, `wss://` in `ws_connect`.

**In short:** a Lychee program can call HTTPS sites, but it cannot serve HTTPS itself. A public website needs a proxy such as nginx or Caddy in front of it.

**Underneath:** the TLS 1.3 code exists only for the client side. A server needs:
- the server side of the handshake;
- signing with a private key (ECDSA P-256 is enough);
- loading certificate and key files (PEM);
- ideally, automatic certificates with ACME (Let's Encrypt).

On Windows, SChannel can also act as a server.

**Why:** it closes the case "an agent builds and deploys a whole site with nothing else".

## 4.2 WebSocket, cookies, sessions, uploads (P1, M)

**In short:** pieces almost every web app needs and that a model would otherwise write by hand, spending tokens and making mistakes.

**Done in std/web:** cookies with safe defaults, signed session cookies (or sessions in std/db), CSRF tokens, urlencoded and `multipart/form-data` forms, static files with content types, ETag, Last-Modified and 304, routes with `:name` parts, and `web_serve` to run a handler with a database on one thread. See [docs/MODULES.md](../modules/web.md) and [examples/app.lych](../../examples/app.lych).

**Still missing:**
- **Done** (0.13): WebSocket servers in `std/ws`, files sent in pieces, Range requests.
- **Done** (0.13): uploads streamed to files under the paths of `http_max_body`.
- A limit per client address, `wss://` in `ws_connect`, and compression (item 4.3).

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

## 4.6 Package manager (P2, L)

**In short:** there is no way to download and reuse other people's Lychee code.

**Underneath:**
- `import "github.com/user/repo/file"` with a version.
- A lock file with content hashes.
- A cache of downloads.
- No central registry needed at first: git hosting is enough.

The HTTP client now exists, so this is possible. Simplicity matters more than features here, because every concept costs model tokens.

**Progress:** done in its minimal form. `lychee add github.com/user/repo@v1.2.0` downloads with git (or, for github.com without git, the archive over HTTPS with curl or PowerShell), writes `lychee.mod` and `lychee.lock` (exact commit and SHA-256 of the files) and locks the packages it needs; `lychee get` fills the cache from the lock; builds read only the cache and check the hash. Rules and reasons are in [docs/REFERENCE.md](../REFERENCE.md#packages) and [docs/RESEARCH.md](../research/07-modules-and-packages.md). **Still open:** `lychee remove` and pruning of packages no longer needed, a registry or search, mirrors.

---
