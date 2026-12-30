# std/net

Connections over TCP, with or without TLS, a server side for them, and datagrams over UDP: for programs that speak a protocol of their own. For HTTP use std/http, for WebSockets std/ws. Windows and Linux. A program that finds out when the certificates of a list of servers end is [examples/certs.lych](../../examples/certs.lych).

```
import "std/net"

fn main() ! {
	c := net_connect("127.0.0.1", 6379)?
	net_write(c, "PING\r\n")?
	println(net_read_line(c)?)
	net_close(c)
}
```

```
net_connect(host str, port int) !NetConn
net_connect_tls(host str, port int) !NetConn     TLS from the start
net_tls(c NetConn, host str) !                   turns an open connection into one with TLS
net_trust(host str, pem str) !                   trust only these authorities for this host
net_tls_accept(c NetConn, id NetIdentity) !       the same as the server, on a connection of net_accept
net_identity(cert str, key str) !NetIdentity     who a server is, from two PEM texts
net_self_signed(names []str, days int) !NetSelfSigned   a new certificate of its own: .cert .key, as PEM texts
net_fingerprint(cert str) !str                   SHA-256 of a certificate (PEM), 64 hex digits
net_cert(c NetConn) !NetCert                     .names .ends (seconds since 1970) .der .version (13 for TLS 1.3, 12 for 1.2)

net_write[T](c NetConn, data T) !                all of a str or a []byte
net_read(c NetConn, n int) !str                  exactly n bytes
net_read_some(c NetConn) !str                    what there is, at least a byte; "" at the end
net_read_line(c NetConn) !str                    without "\n" or "\r\n"; at most 65536 bytes (NET_LINE)
net_wait(c NetConn, ms int) !bool                whether there is something to read, or the end, within ms
net_timeout(c NetConn, ms int) !                 longest time of one call; 30000 at first, 0 is for ever
net_peer(c NetConn) str                          IPv4 address of the other side
net_close(c NetConn)

net_listen(port int) !NetListener                0 takes a free port
net_port(l NetListener) int
net_accept(l NetListener) !NetConn               waits; fails once the listener is closed
net_stop(l NetListener)

udp_open(port int) !Udp                          0 takes a free port
udp_port(u Udp) int
udp_send(u Udp, host str, port int, data str) !  at most 65507 bytes
udp_recv(u Udp, ms int) !UdpPacket               .data .host .port; fails after ms, 0 waits for ever
udp_close(u Udp)

put_u16(out []byte, v int)   put_u32   put_u64   adds a number, highest byte first
get_u16[T](data T, at int) int   get_u32   get_u64      of a str or a []byte
put_u16_le  put_u32_le  put_u64_le  get_u16_le  get_u32_le  get_u64_le     lowest byte first
sign_extend(v int, bits int) int                      sign_extend(get_u32(s, 0), 32) reads an i32
```

## Errors and time

- **An error closes the connection.** The exception is `timed out waiting for HOST` of a read: what came so far stays for the next call, so waiting for a message for a while and going on is safe. After a failed write nobody knows how much arrived, so that closes it too. Every other end must be closed with `net_close`: nothing does it by itself when a variable goes away.
- **The limit is for the whole call**, not for each wait in it: a server that sends a byte now and then holds nobody longer than `net_timeout` says. Bytes that move give the call more time, a second for each 16 KB, so much data over a slow line is not cut off. Connecting and the TLS handshake have 30 seconds. Looking up a name is up to the system and not counted.
- **Nothing is cut in silence.** An end inside `net_read` or `net_read_line` is an error. Over TLS an end without the closing word of TLS (`close_notify`) is one everywhere, also in `net_read_some`: anybody on the way could have cut the connection. Some servers leave that word out; the bytes before it have been read by then.
- Announced lengths cost no memory: `net_read(c, n)` grows with what arrives. Still check a length from outside before you wait for that much.

## Threads

A connection belongs to one thread. Sent to another one, by `spawn` or on a channel, it goes over to it with everything it has read ahead and its TLS state: whoever uses it first after that has it, and every other copy fails with `the connection to HOST belongs to another thread now`. `net_close` of such a copy does nothing. So a server is

```
fn main() ! {
	l := net_listen(7000)?
	while true { spawn(serve, net_accept(l)?) }
}

fn serve(c NetConn) {
	while true {
		line := net_read_line(c) catch e { break }
		net_write(c, upper(line) + "\n") catch e { break }
	}
	net_close(c)
}
```

One thread cannot read while another writes. A thread that has to do both waits for each side in turn with `net_wait`. A `NetListener` and a `Udp` may be used and closed by any number of threads at the same time.

`net_listen` and `udp_open` are open to every interface of the machine, and with `LYCHEE_HOST=127.0.0.1`, which `lychee test` sets, to this machine only. There is no limit on the number of connections: count them in a server that strangers reach.

## TLS

The certificate of the server is always checked: a valid chain to an authority that the system trusts, the dates, and the host name given to `net_connect_tls` or `net_tls`. There is no switch to turn that off. For a server with a certificate of one's own, `net_trust("db.internal", read_file("ca.pem")?)?` makes the program trust the certificates in that text, and no others, for that one host. It counts for all threads, and for `https://` and `wss://` addresses of that host.

`net_tls` is for protocols that begin in plain text (STARTTLS of mail, the SSLRequest of PostgreSQL). It refuses to start when bytes are left that nobody has read: somebody on the way can add words behind the last plain answer, which the program would later take for words of the server. The name to give is the one the program was told to connect to, not one that the server sent.

On Linux and macOS, and on Windows for hosts named with `net_trust`, the client is the one of Lychee: TLS 1.3, and 1.2 with the ciphers that are still sound (as for https, [LINUX.md](../LINUX.md)). All other hosts on Windows go through SChannel, the TLS of the system, which has 1.3 from Windows 11 on. Client certificates and ALPN are not offered. Names in certificates cover DNS names and IPv4 addresses.

## A TLS server

`net_tls_accept` turns an accepted connection into one with TLS; after it the connection is read, written and closed as any other. TLS 1.3 only, the code of [std/tls13](tls13.md), on Windows, Linux and macOS.

```
import "std/net"
import "std/fs"

fn main() ! {
	if !exists("cert.pem") {
		own := net_self_signed(["my-server"], 3650)?
		write_file("cert.pem", own.cert)?
		write_file("key.pem", own.key)?          // nobody else may read this file
	}
	id := net_identity(read_file("cert.pem")?, read_file("key.pem")?)?
	println(net_fingerprint(read_file("cert.pem")?)?)
	l := net_listen(7000)?
	while true { spawn(serve, net_accept(l)?, id) }
}

fn serve(c NetConn, id NetIdentity) {
	net_timeout(c, 6000) catch e { return }
	net_tls_accept(c, id) catch e { return }     // the reason is in e, and c is closed
	net_write(c, "hello\n") catch e { return }
	net_close(c)
}
```

A client that has `cert.pem` trusts it and nothing else. The name is one that the certificate has; the address may be any:

```
net_trust("my-server", pem)?
c := net_connect("192.168.1.20", 7000)?
net_tls(c, "my-server")?
```

- **A client that only knows the fingerprint** can get the certificate from anybody, also from the server itself in plain text, as long as it compares `net_fingerprint(pem)?` with what it knows before `net_trust`. A shortened fingerprint should keep 128 bits.
- **A client that wants TLS 1.3 and nothing older** asks after `net_tls`, before it sends anything: `if net_cert(c)?.version < 13 { net_close(c) }`. A Lychee server speaks nothing older, and nobody on the way can talk the two sides down.
- **Call it in the thread of the connection**, as above: it waits for the client. All of the handshake has the time of one call, `net_timeout`, whether the client sends nothing or a byte now and then. With `net_timeout(c, 0)` it has none: never do that where strangers can connect.
- **After words in plain text** (STARTTLS) it works too. Bytes of the client that were read before it are taken for TLS, never for words of the protocol.
- `net_self_signed` takes DNS names and IPv4 addresses, 1 to 36,500 days, and makes a P-256 key. The certificate is good for that long from now on, and since two days ago for clients whose clock is late, and can sign no others. A program that uses one for many years needs no other authority; there is also no way to take it back but to change it at both ends.
- `net_identity` takes any certificate for a server (P-256, P-384 or RSA), with those that signed it behind it. It stays in memory until the program ends: make it once. The same texts give the same one.
- Every connection needs its `net_close`: with TLS it holds some memory besides the socket.
- Sessions are not resumed: each connection makes a whole handshake. A client that names protocols (ALPN) gets no answer to that.

## Limits

Connections go to IPv4 and IPv6 addresses; `net_listen` and UDP use IPv4. No broadcast or multicast, no Unix sockets, no closing of one direction alone. A small write goes out at once (`TCP_NODELAY`): put a message together in a `[]byte` and write it with one call.

## Speed

100 MB on one machine, from and to Python, in milliseconds (22 December 2026, machine in use by others): plain 160 in and 320 to 620 out, with TLS 240 to 470 in and 460 to 1,130 out.

## Tests

[tests/net.lych](../../tests/net.lych) has the servers on threads of its own. [tests/tools/net_check.py](../../tests/tools/net_check.py) has Python and `openssl s_server` on the other side: 100 MB in both directions, a connection that ends or is reset after every byte, one that is cut at every byte of a TLS session, servers that send or take a byte now and then, ten wrong certificates, and UDP. [tests/net_tls.lych](../../tests/net_tls.lych) has the server side of TLS: `openssl` as its client and as the server of `net_trust`, wrong and expired certificates, one without its key, an old version, cut, changed, random and slow handshakes, 200 connections at once. `fuzz_parsers.lych` compares reads of every kind with the bytes that were sent.
