# std/mail

Sending mail through a mail server (SMTP), with TLS always and the certificate checked. Receiving mail is not part of it. Windows and Linux. [examples/reset.lych](../../examples/reset.lych) is a site whose passwords are set anew by mail.

```
import "std/mail"

fn main() ! {
	m := mail_open(env("MAIL_URL") or "dir:outbox")?     // smtp://user:password@smtp.example.com
	mail_send(m, Mail{
		from: "Shop <shop@example.com>",
		to: ["Ann Lee <ann@example.org>"],
		subject: "Your order",
		text: "It is on its way.",
		html: "<p>It is on its way.</p><img src=\"cid:logo\">",
		files: [
			MailFile{name: "invoice.pdf", data: read_file("invoice.pdf")?},
			MailFile{name: "logo.png", data: read_file("logo.png")?, id: "logo"},
		],
	})?
}
```

```
mail_open(url str) !Mailer                 reads the address of the server; opens no connection yet
mail_send(m Mailer, mail Mail) !str        to all recipients or to nobody; returns the Message-ID
mail_again(error str) bool                 whether the same message may get through later
mail_address(text str) !str                "Ann <ann@example.org>" gives ann@example.org; fails when it is none
mail_close(m Mailer)                       ends the connections that rest

struct Mail { from str  to []str  cc []str  bcc []str  reply_to str  subject str  text str  html str
              files []MailFile  headers map[str]str }
struct MailFile { name str  data str  type str  id str }
```

## The message

- `from`, one of `to`, `cc` and `bcc`, and `text` or `html` are needed. With both, the reader's program shows the one that it can; give both, since a message with html alone looks like advertising to many filters.
- **An address** is `ann@example.com` or `Ann Lee <ann@example.com>`, one in each text. The name may have any characters, commas and quotes too; what is between the last `<` and the end is the address. So `"${name} <${email}>"` with values from a form is always one recipient. Its form is checked, not whether somebody reads the mail there. Not supported: letters outside of ASCII in the address itself (a domain has a form with `xn--`), quoted names before the `@`, `[1.2.3.4]`, and domains without a dot except `localhost`.
- **`bcc`** gets the message, and no header says so.
- **`files`**: `data` is what `read_file` returns. `type` follows from the name when it is left out. A file with an `id` is a picture of the html, `<img src="cid:ID">`.
- **`headers`** adds others: `{"List-Unsubscribe": "<https://example.com/u/123>"}`, `{"Auto-Submitted": "auto-generated"}`, or a `Message-ID` or `Date` of your own. Those made from the fields of `Mail` are refused.
- A line break or another control character in an address, a name, a subject or a header is an error, so no text from outside can add a header or a command.
- Text that is not ASCII is sent in the forms that every program reads. Bytes that are not UTF-8 become U+FFFD, and line ends of any kind the one of mail.

## Errors

The message ends with `(try again)` or `(do not try again)`, and `mail_again` reads that:

```
mail_send(m, mail) catch e {
	if mail_again(e) { return later(mail) }
	log_error("mail", e)
	return
}
```

- **Try again:** the server said so (an answer of 4xx), could not be reached, broke off, or its certificate is wrong.
- **Do not:** an answer of 5xx, or a message that is refused here before anything is sent.
- The error names every recipient that the server refused, with its answer. Then nobody got the message: leave the wrong ones out and send again.
- When the connection breaks after the whole message was given away, the error says that it may have been sent. A second try can then make two of it; with the same `Message-ID` in `headers`, some mailboxes show one.

`mail_send` waits for the server, often a second or more. In a site, give the message to a thread, as the example does; that also hides from the visitor whether there is an account. Mail that must not get lost when the program ends goes through [std/jobs](jobs.md).

A `Mailer` keeps its connections: a message goes over one that rests, and several threads get one each. One that rested for a minute, or was ended by the server, is replaced.

## The URL

| URL | |
|---|---|
| `smtp://user:password@host` | port 587, TLS by STARTTLS. A server that does not offer it gets nothing |
| `smtps://user:password@host` | port 465, TLS from the start |
| `dir:outbox` | no server: into this directory, for tests and development |

Special characters of the password are written as `%XX`. Without a user nothing is proved, for servers that know the machine. `?name=value` sets:

| Setting | |
|---|---|
| `ca=ca.pem` | the authority of this server, in place of those of the system |
| `auth=plain`, `login`, `xoauth2` | the way of signing in; without it PLAIN, or LOGIN when the server has only that. For `xoauth2` the password is the access token, which ends after some time: open a new Mailer with the next one |
| `name=app.example.com` | how this machine calls itself; `[127.0.0.1]` without it |
| `timeout=30` | seconds to connect and for each answer; four times that for the answer to a whole message |
| `dkim=key.pem&selector=mail` | signs each message for the domain of `from` |
| `tls=off` | no TLS, only for a server on this machine (`localhost`, `127.*`) |

There is no setting that turns the check of the certificate off.

**DKIM.** Most mail services sign by themselves; a server of your own may not. `openssl genrsa -out dkim.pem 2048` makes a key, and its public half goes into the DNS as the TXT record `mail._domainkey.example.com`, with `v=DKIM1; k=rsa; p=` and the output of `openssl rsa -in dkim.pem -pubout -outform der | openssl base64 -A`. Signatures are `rsa-sha256`, `relaxed/relaxed`; `dkim` works with `dir:` too.

## In tests

`dir:outbox` writes two files for each message, whose names sort in the order of sending: `NAME.eml`, the bytes that a server would get, which mail programs open, and `NAME.json`, the `Mail` itself with `bcc` and without the data of files:

```
for f in list_dir("outbox")? {
	if ends_with(f, ".json") { println(json_decode[Mail](read_file("outbox/${f}")?)?.text) }
}
```

## Limits

A message is in memory as a whole: 53 MB for a file of 20 MB, which counts itself. One message for each `mail_send`: a list of a thousand readers is a thousand calls, and rules of the mail service about their number are yours to keep. No client certificates, no `SMTPUTF8`, no delivery reports. Whether a message ends in the inbox depends on the sender's domain (SPF, DKIM, DMARC), not on this module.

## Tests

It has **not met a real mail service** yet. [tests/mail.lych](../../tests/mail.lych) has a small server of its own. [tests/tools/mail_check.py](../../tests/tools/mail_check.py) reads random messages in 14 scripts back with Python's `email` and compares every field; checks DKIM with a verifier written from the RFC; and runs servers that refuse at each step, end after every byte, never end, slip words in before TLS, show wrong certificates, damage their answers, and say the password back.
