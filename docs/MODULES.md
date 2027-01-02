# Standard library modules

Modules beyond the core. Each is written in Lychee and gives the same on Windows and Linux; [WASM.md](WASM.md) and [EMBEDDED.md](EMBEDDED.md) say what programs for a page or a chip lack. The core, std/fs, std/json, std/http and threads are in the [reference](REFERENCE.md). Import one with `import "std/name"`. `lychee summary std/name` prints its signatures. Names starting with `__` inside a module are internal.

## Parts

Each part is a file of `docs/modules/`; open only the one you need.

| Section | |
|---|---|
| [std/math](modules/math.md) | Floating point math in pure Lychee. |
| [std/big](modules/big.md) | Whole numbers of any size and exact fractions. |
| [std/decimal](modules/decimal.md) | Exact decimal numbers with explicit rounding, for money. |
| [std/time](modules/time.md) | Dates, time zones, ISO 8601 and RFC 2822, sums and differences. |
| [std/encoding](modules/encoding.md) | Hex and base64 text encodings of bytes. |
| [std/pack](modules/pack.md) | Floats and whole numbers as 32-bit and 16-bit ones in a `[]byte`, for WebGPU, sound and files. |
| [std/hash](modules/hash.md) | Hash functions. |
| [std/crypto](modules/crypto.md) | Cryptography. |
| [std/x509](modules/x509.md) | X.509 certificates: DER parsing, signature checks and chain validation for https on Linux (std/tls), and the PEM files of servers (std/tls13). |
| [std/tls13](modules/tls13.md) | TLS 1.3 (RFC 8446): the server side for std/http, the same on both systems, and the pieces of the key schedule that the client for Linux (std/tls) shares. |
| [std/heap](modules/heap.md) | A priority queue: items come out smallest key first. |
| [std/deque](modules/deque.md) | A queue with two ends: push and pop at the front and at the back. |
| [std/linalg](modules/linalg.md) | Vectors and matrices of floats. |
| [std/sparse](modules/sparse.md) | Large matrices that are mostly zeros, and systems with them. |
| [std/solve](modules/solve.md) | Equations, integrals, differential equations, minima, linear programming, splines, curve fitting. |
| [std/special](modules/special.md) | The error function, gamma, beta and their incomplete forms. |
| [std/stats](modules/stats.md) | Statistics: means, percentiles, regression, distributions, random numbers, tests. |
| [std/fourier](modules/fourier.md) | The Fourier transform of any length, convolution, power spectra, filters. |
| [std/csv](modules/csv.md) | CSV text as rows of fields, following RFC 4180, whole or row by row. |
| [std/compress](modules/compress.md) | gzip, zlib and deflate, whole or in pieces, with a limit on what comes out. |
| [std/zip](modules/zip.md) | Zip archives: read, unpack, write. |
| [std/xlsx](modules/xlsx.md) | Spreadsheets (.xlsx): read as text or structs, written with widths and formats. |
| [std/pdf](modules/pdf.md) | PDF files, written: text, tables over several pages, images, fonts of your own, links. |
| [std/args](modules/args.md) | Command-line arguments as a struct or an enum, with help and errors. |
| [std/regex](modules/regex.md) | Regular expressions without backtracking blowup. |
| [std/regex_full](modules/regex_full.md) | Regular expressions with everything, and with a limit of steps. |
| [std/template](modules/template.md) | A small text template engine for HTML. |
| [std/url](modules/url.md) | URLs, percent-encoding and query strings. |
| [std/db](modules/db.md) | Embedded database in one file, with a write-ahead log. |
| [std/proc](modules/proc.md) | Programs in the background: start, watch, limit, end with all they started. |
| [std/ai](modules/ai.md) | Language models of any provider: conversations, typed answers, tools, words as they come. |
| [std/postgres](modules/postgres.md) | A client for PostgreSQL: a pool, rows as maps and structs, transactions. |
| [std/mail](modules/mail.md) | Sending mail: SMTP with TLS, html, files, DKIM, and a directory for tests. |
| [std/app](modules/app.md) | Server, page and Android app in one project, with accounts, live data and the last data offline. |
| [std/ui](modules/ui.md) | Interactive pages without JavaScript, for programs built with --target wasm. |
| [std/notify](modules/notify.md) | Notifications of an app for Android or iOS, now or at a time. |
| [std/phone](modules/phone.md) | What a phone has around an app: sharing, the place, the screen, work while it is closed. |
| [std/peer](modules/peer.md) | Servers whose certificate a person has accepted, for an app for Android. |
| [std/js](modules/js.md) | JavaScript around a program built with --target wasm: a page, or node. |
| [std/bus](modules/bus.md) | I2C and SPI on chips and Linux, recordings of them, and drivers: std/bmi270, std/st7789. |
| [std/chip](modules/chip.md) | The pins and device registers of a microcontroller, for programs built with --target esp32c3 or esp32s3. |
| [std/web](modules/web.md) | Websites on top of std/http, safe by default. |
| [std/oauth](modules/oauth.md) | Sign in with an OpenID provider or GitHub, and passkeys. |
| [std/ws](modules/ws.md) | WebSockets (RFC 6455): the server side on top of http_serve, and a client for ws:// and wss://. |
| [std/wire](modules/wire.md) | Functions of another program, server, page or chip, called like one's own; old versions checked at build time. |
| [std/log](modules/log.md) | Log lines with levels and fields, and counters and times for Prometheus. |
| [std/jobs](modules/jobs.md) | Work for later in a table of std/db: tried again after failures and restarts, and at set times. |
| [std/serial](modules/serial.md) | Serial ports: boards, sensors and everything behind a USB cable that is one. |
| [std/net](modules/net.md) | Connections over TCP and TLS, and datagrams over UDP, for programs that speak a protocol of their own. |
