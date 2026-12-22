# The libraries that would make the greatest difference

Twelve at most, in the order in which they are worth building. The measure is what people ask coding agents for: sites with accounts, internal tools, dashboards, services that connect other services, reports. Something that nobody can build around today counts more than something nice. The work packages are in [todo/PLAN.md](todo/PLAN.md).

What they have in common:

- **Free when unused.** Only library functions that a program reaches are compiled. So a library has no table filled at start, no thread of its own before the first call, and no other library in its imports that a simple use does not need.
- **Cost in the specification.** `SPEC.md` gets one or two words in its list of modules, about 5 tokens in every session. The rest is a section on demand, `lychee spec NAME`. For scale: today `csv` costs 37 tokens, `ws` 129, `db` 362, `http` 821. The limits below are goals.
- **Proof.** Tests against a server or program written by others, not only against ourselves; every reader of outside data fuzzed; the checking mode; Windows and Linux; one real program in `examples/` that uses it.

| | Library | Lets a program | For whom | Systems | Spec | Size | Needs |
|---|---|---|---|---|---|---|---|
| 1 | `std/net` | open TCP connections, with or without TLS, serve them, send UDP | every library below, every other protocol | Windows, Linux; chips later | 120 | M | |
| 2 | `std/postgres` | use the database that most existing systems have | systems with more than one server, or with data already there | Windows, Linux | 200 | M | 1 |
| 3 | `std/ai` | call a language model: text, typed answers, tools, words as they come | assistants, search, sorting of mail and documents | Windows, Linux | 200 | M | 1 |
| 4 | `std/mail` | send mail, with attachments and HTML | sign-up, password reset, reports, alarms | Windows, Linux | 80 | S | 1 |
| 5 | `std/log` | write logs with fields and levels, count and time things for Prometheus | everything that runs unattended | all; chips print | 100 | S | |
| 6 | `std/ui` | build interactive pages in Lychee, without JavaScript | dashboards, editors, internal tools | browser | 300 | L | |
| 7 | `std/oauth` | sign in with Google, GitHub or a company account, and with passkeys | sites with accounts | Windows, Linux | 200 | M | 1 for tests |
| 8 | `std/jobs` | do work later, every night, again after a failure, also after a restart | mail, imports, reports, calls of slow services | Windows, Linux | 120 | S | |
| 9 | `std/bus` | talk to sensors and displays over I2C and SPI, the same on a chip and a Raspberry Pi | devices | ESP32-S3, Linux, simulated anywhere | 200 | M | |
| 10 | `std/serial`, `std/ble` | use serial ports, and Bluetooth Low Energy through a radio chip behind one | devices, tools for them | Windows, Linux, ESP32-S3 | 80 and 250 | S and L | 9 for chips |
| 11 | `std/xlsx` | read and write spreadsheets | offices: what people upload and want back | all but chips | 120 | S | |
| 12 | `std/pdf` | write invoices, tickets and reports | the same | all but chips | 200 | M | |

## Why, one by one

1. **`std/net`.** The single point of failure of the whole list. Sockets exist inside the library and no program can reach them, so a missing protocol cannot be added by anybody. It also gives `wss://` to `ws_connect`, and answers of `http_fetch` in pieces. *Proof:* echo programs against Python, TLS against `openssl s_server`, connections cut at every byte.
2. **`std/postgres`.** [57.9% of the developers asked by Stack Overflow in 2026](https://survey.stackoverflow.co/2026/technology) use PostgreSQL, more than any other database. std/db is good for one program on one machine and is no answer to "connect to our database". Rows become structs as in std/db; values go only as parameters, so there is no text to inject into. SCRAM needs HMAC and PBKDF2, which std/crypto has. *Proof:* a server of version 17 started by the test; the same results as `psql`; hostile answers of a false server.
3. **`std/ai`.** One set of functions over the two forms of request in use (Anthropic's messages, and the chat form of OpenAI that many others and local servers speak), with the address and the model named by the program. A struct as the wanted answer, a list of functions as tools. No list of models or prices in it: those change. *Proof:* a false server that replays recorded answers, cut and damaged ones too; a local model server. A run against paid services needs the owner.
4. **`std/mail`.** Without it a site cannot confirm an address or reset a password. SMTP with TLS from the start or by STARTTLS, a line break in an address or subject refused. Receiving mail is not planned. *Proof:* a mail server in Python's standard library or a small one of ours; messages read back by Python's `email`.
5. **`std/log`.** Everybody writes this, each time in another way. One line of JSON or text per event, the request it belongs to, `/metrics` in the text form of Prometheus. Secrets are the danger: values of fields named like a password are left out. *Proof:* lines read by a JSON parser with hostile text in them; cost of a line that is switched off.
6. **`std/ui`.** Pages can be made with std/web, but what moves in them is JavaScript written by hand, a second language in every project. State, a function from state to elements, events. It costs most of all, and the tokens decide: the same three small apps in Lychee, in plain JavaScript and in React. If it is not shorter than plain JavaScript, it is not built. *Proof:* those apps in Chrome through `tests/tools/wasm_browser.py`; escaping of all text.
7. **`std/oauth`.** Sign-in written anew for each site is an easy place for a hole. OpenID Connect with PKCE, and passkeys (WebAuthn) checked with the ECDSA and RSA code there is. *Proof:* a false provider that lies in each field in turn; the published examples of the standards; a virtual authenticator in Chrome.
8. **`std/jobs`.** A table in std/db (or PostgreSQL later), a worker, tries with growing pauses, times such as "every day at 6 in this zone". The mistake everybody makes is to lose or repeat work at a crash. *Proof:* the process killed at thousands of moments, as `db_power.py` does; every job done at least once, and the documentation says "at least".
9. **`std/bus`.** Not what most people ask for: it is here because one of the goals is the same language on microcontrollers, and pins alone do not reach a sensor. Chapter [20](todo/20-devices-and-radio.md) has the design. *Proof:* two controllers of the chip talking to each other; one real sensor and one display.
10. **`std/serial` and `std/ble`.** The first is small, opens Windows and Linux to every board, and gives `lychee flash`. The second is a Bluetooth host in Lychee over HCI, the public interface between software and radio, so the radio chip can be of any maker and the main chip too. *Proof:* recorded traffic, a false controller, a phone.
11. **`std/xlsx`.** CSV exists and opens in every spreadsheet, so this is about files that people upload, about several sheets, dates and amounts that stay numbers. std/zip is there; what is new is a small reader of XML that refuses entities. *Proof:* files written by other programs; hostile archives.
12. **`std/pdf`.** Text with the 14 fonts every reader has and embedded TrueType, tables, lines, PNG and JPEG placed as they are. Writing only. *Proof:* text taken out again by another program, pages compared as pictures.

## Not now, and why

- **MySQL, Redis, S3, MQTT, Kafka clients:** once `std/net` exists they are packages that anyone can write. The rows of PostgreSQL first show how such a package should look.
- **Images (reading, resizing):** decoders of hostile files are large and risky, and a browser can resize before the upload. Next in line after these twelve.
- **Reading PDF:** a very large format with no end of broken files; other programs do it, through `run`.
- **Terminal interfaces:** rarely what somebody needs; `std/args` covers tools.
- **GPU, machine learning, symbolic math:** people will not leave Python for these.
- **gRPC and GraphQL:** nothing asked for them; gRPC needs HTTP/2.
- **An ORM or SQL builder:** `std/postgres` takes SQL as it is, and models know it well.
- **Wi-Fi inside the main chip:** see [20.5](todo/20-devices-and-radio.md). It needs the closed code of the maker, or a second chip.
- **A client library for each service (Stripe, Slack, Google):** JSON over https is short already, and such libraries age.
