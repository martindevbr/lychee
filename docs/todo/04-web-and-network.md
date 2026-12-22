# 4. Web and network

## 4.1 Automatic certificates in the field, and what else HTTPS servers lack (P2, M)

**In short:** `http_tls_auto` gets and renews certificates (ACME, HTTP-01), and `http_tls` takes P-256, P-384 and RSA keys.

**What is missing:** a first run against Let's Encrypt's staging side with a real name, which only the owner of a name can start; servers on IPv6; wildcard names (DNS-01); renewal hints (ARI); P-384 and X25519MLKEM768 key exchange.

## 4.3 HTTP/2 (P3, L)

**In short:** many requests over one connection. HTTP/1.1 with kept connections serves most needs, and a proxy in front speaks HTTP/2 to browsers. In doubt: nothing asked for it yet; gRPC would.

## 4.4 TLS 1.2 on Linux, revocation, missing intermediates (P2, M)

**In short:** some older servers speak only TLS 1.2, and those fail on Linux today.

**Underneath:** TLS 1.2 has a different handshake and key schedule. Supporting it safely means the ECDHE suites with AEAD ciphers only, no RSA key exchange and no CBC. Revocation (OCSP) and fetching missing intermediate certificates (AIA) are also absent. Windows fetches the intermediates through SChannel.

## 4.6 Package manager: removing a package (P3, S)

**In short:** `lychee add` and `lychee get` download, pin and check packages from git. A package that is no longer needed stays in `lychee.lock` until it is taken out by hand: `lychee remove` is missing.
