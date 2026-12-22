# HTTP client

A local server ([docs/bench/http_server.lych](../bench/http_server.lych)) answers each GET with 1 KB. The clients make sequential requests to it: Lychee with `http_get` ([http_get.lych](../bench/http_get.lych)), Rust with a minimal client over `std::net::TcpStream` written for the test, since its standard library has no HTTP client ([http_get.rs](../bench/http_get.rs)), and Python with `http.client` ([http_get.py](../bench/http_get.py)). Windows 11, median of five runs, on a machine that was busy with other work at the time, so the absolute times are high and only the ratios mean much.

| | Lychee | Rust | Python 3.13 |
|---|---|---|---|
| 10,000 requests on one kept connection | 60 us each | 53 us each | 290 us each |
| 1,000 requests, the server closing each connection | 0.44 ms each | 0.32 ms each | 1.3 ms each |

Lychee is close to the hand-written Rust client and 3 to 5 times faster than Python. Its client does more than the Rust one: it parses the URL, builds the header map of every response and handles chunked bodies and redirects.
