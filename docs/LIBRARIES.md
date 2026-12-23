# The libraries that would make the greatest difference

Twelve, in the order in which they were worth building when the list was made, in December 2026. The measure is what people ask coding agents for: sites with accounts, internal tools, dashboards, services that connect other services, reports.

**Nine exist.** `std/ui`, `std/serial` with `std/ble`, and `std/pdf` do not. The numbers stay, since other pages name them. The work packages are in [todo/PLAN.md](todo/PLAN.md).

What they have in common:

- **Free when unused.** Only library functions that a program reaches are compiled. So a library has no table filled at start, no thread of its own before the first call, and no other library in its imports that a simple use does not need.
- **Cost in the specification.** `SPEC.md` gets one or two words in its list of modules, about 5 tokens in every session. The rest is a section on demand, `lychee spec NAME`. The column Spec has what a section costs in tokens; for those that do not exist it is a goal.
- **Proof.** Tests against a server or program written by others, not only against ourselves; every reader of outside data fuzzed; the checking mode; Windows and Linux; one real program in `examples/` that uses it.

| | Library | Lets a program | Systems | Spec | State |
|---|---|---|---|---|---|
| 1 | [std/net](modules/net.md) | open TCP connections, with or without TLS, serve them, send UDP | Windows, Linux | 117 | since 0.17 |
| 2 | [std/postgres](modules/postgres.md) | use the database that most existing systems have | Windows, Linux | 148 | since 0.18, tested with a real server |
| 3 | [std/ai](modules/ai.md) | call a language model: text, typed answers, tools, words as they come | Windows, Linux | 194 | since 0.19; **never tried with a real provider** |
| 4 | [std/mail](modules/mail.md) | send mail, with attachments and HTML | Windows, Linux | 134 | since 0.20; **never tried with a real provider** |
| 5 | [std/log](modules/log.md) | write logs with fields and levels, count and time things for Prometheus | all; chips print | 100 | since 0.18 |
| 6 | `std/ui` | build interactive pages in Lychee, without JavaScript | browser | 300 | missing, L |
| 7 | [std/oauth](modules/oauth.md) | sign in with Google, GitHub or a company account, and with passkeys | Windows, Linux | 58 | since 0.23; **never tried with a real provider** |
| 8 | [std/jobs](modules/jobs.md) | do work later, every night, again after a failure, also after a restart | Windows, Linux | 120 | since 0.18 |
| 9 | [std/bus](modules/bus.md) | talk to sensors and displays over I2C and SPI | ESP32-S3; Linux, not tried with a device; recordings anywhere | 189 | since 0.18 |
| 10 | `std/serial`, `std/ble` | use serial ports, and Bluetooth Low Energy through a radio chip behind one | Windows, Linux, ESP32-S3 | 80 and 250 | missing, S and L |
| 11 | [std/xlsx](modules/xlsx.md) | read and write spreadsheets | all but chips | 122 | since 0.18; not tried with files saved by Excel or LibreOffice |
| 12 | `std/pdf` | write invoices, tickets and reports | all but chips | 200 | missing, M |

## Why the three that are missing

- **Number 6.** **`std/ui`.** Pages can be made with std/web, but what moves in them is JavaScript written by hand, a second language in every project. State, a function from state to elements, events. It costs most of all, and the tokens decide: the same three small apps in Lychee, in plain JavaScript and in React. If it is not shorter than plain JavaScript, it is not built. *Proof:* those apps in Chrome through `tests/tools/wasm_browser.py`; escaping of all text.
- **Number 10.** **`std/serial` and `std/ble`.** The first is small, opens Windows and Linux to every board, and gives `lychee flash`. The second is a Bluetooth host in Lychee over HCI, the public interface between software and radio, so the radio chip can be of any maker and the main chip too. *Proof:* recorded traffic, a false controller, a phone.
- **Number 12.** **`std/pdf`.** Text with the 14 fonts every reader has and embedded TrueType, tables, lines, PNG and JPEG placed as they are. Writing only. *Proof:* text taken out again by another program, pages compared as pictures.

## Not now, and why

- **MySQL, Redis, S3, MQTT, Kafka clients:** with `std/net` they are packages that anyone can write; `std/postgres` shows how one can look.
- **Images (reading, resizing):** decoders of hostile files are large and risky, and a browser can resize before the upload. Next in line after these twelve.
- **Reading PDF:** a very large format with no end of broken files; other programs do it, through `run`.
- **Terminal interfaces:** rarely what somebody needs; `std/args` covers tools.
- **GPU, machine learning, symbolic math:** people will not leave Python for these.
- **gRPC and GraphQL:** nothing asked for them; gRPC needs HTTP/2.
- **An ORM or SQL builder:** `std/postgres` takes SQL as it is, and models know it well.
- **Wi-Fi inside the main chip:** see [20.5](todo/20-devices-and-radio.md). It needs the closed code of the maker, or a second chip.
- **A client library for each service (Stripe, Slack, Google):** JSON over https is short already, and such libraries age.
