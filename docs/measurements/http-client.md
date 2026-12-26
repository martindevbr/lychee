# HTTP client

A local server ([docs/bench/http_server.lych](../bench/http_server.lych)) answers each GET with 1 KB. The clients make sequential requests to it: Lychee with `http_get` ([http_get.lych](../bench/http_get.lych)), Rust with a minimal client over `std::net::TcpStream` written for the test, since its standard library has no HTTP client ([http_get.rs](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/http_get.rs)), and Python with `http.client` ([http_get.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/http_get.py)). Windows 11, median of five runs, on a machine that was busy with other work at the time, so the absolute times are high and only the ratios mean much.

| | Lychee | Rust | Python 3.13 |
|---|---|---|---|
| 10,000 requests on one kept connection | 60 us each | 53 us each | 290 us each |
| 1,000 requests, the server closing each connection | 0.44 ms each | 0.32 ms each | 1.3 ms each |

Since then the client keeps its receive buffer (a new one of 64 KB had to be cleared for each request, 1.6 us) and sets the time limit of a kept connection only when it changes (two system calls). Measured again on 22 December 2026, 15 runs of 8,000 requests in turns: 62 us against 65 before and 58 for Rust on Windows, 81 against 82 and 77 on Linux. Both programs now make one `send` and one `recv` per request; the client's own work is about 2 us of the total, and the rest is the system and the server.

With 0.20 and nothing else running, medians of nine runs of 8,000 requests in turns on Linux: 56.6 us against 53.6 for Rust. With 0.35.0 on 24 December: 55.1 against 52.2. After 0.44 on 25 December, medians of five runs of 20,000 requests in turns: 56.5 against 53.9. The profile of the client is flat: of some 2 us, no part takes more than a few tenths.

After 0.47, on 26 December 2026, the client takes the URL and the headers apart where they stand, writes the request in one piece and makes no map that it does not need: 8,800 instructions and 17 objects for each request instead of 13,600 and 34 (3,900 instructions for the Rust program, which does less), with one `send` and one `recv` as before. Medians of 15 runs of 20,000 requests in turns on Linux, on a machine in use by others: 61.0 us against 65.5 before and 59.7 for Rust.

Lychee is close to the hand-written Rust client and 3 to 5 times faster than Python. Its client does more than the Rust one: it parses the URL, builds the header map of every response and handles chunked bodies and redirects.
