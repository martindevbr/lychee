# std/peer

Servers with a certificate that no authority has signed, for an app for Android ([ANDROID.md](../ANDROID.md)): a program on the computer at home, a device in the same network. A person accepts the certificate once, and from then on the app speaks to a server that shows this certificate and to no other. `lychee.mod` needs the line `app allow peers`. An app for iOS cannot do it yet, and its build says so.

```
import "std/peer"

peer_look(url, wait int, f fn(Peer))                    the print of the server's certificate; sends no request
peer_ask(url, print, a PeerAsk, f fn(Peer))             a request to the server with this print
peer_open(url, print, f fn(Peer))                       its page in the place of the app's own; f hears when it has ended
peer_close()                                            ends that page
peer_back(f fn())                                       from now on f decides what back does in that page
peer_key(name)                                          presses Escape, Enter, Tab or an arrow such as ArrowUp in it
peer_find(port, wait int, f fn([]str))                  the addresses in the network of the phone where a server answers
peer_hear(port, wait int, f fn(str, str))               what programs in that network send to everybody by UDP
peer_print(text) str                                    a print as people write it, as 64 digits; "" when it is none

struct Peer { ok bool  status int  print str  body str }
struct PeerAsk { method str  headers map[str]str  body str  wait int }
```

```
peer_look("https://192.168.0.9:8443", 5000, p => { s.shown = p.print })
// The person compares s.shown with what the computer shows on its own screen, and says yes.
peer_ask("https://192.168.0.9:8443/list", s.shown, PeerAsk{}, p => { if p.ok { s.list = p.body } })
```

- **The print** is the SHA-256 of the certificate. It is compared inside the handshake of TLS, before a byte of the request leaves, and anew for every request. The name in the certificate, its dates and who signed it do not count. An empty print is refused.
- **Show it, and let a person compare.** `peer_look` tells who answers, not whether that is the right one: somebody in the same network can answer too. The server has to show its print where only its owner sees it, on its own screen or as a QR code.
- **Answers.** Without an answer `status` is 0 and `body` says why; `print` is what the server showed, also when it was refused, so the app can say that the certificate has changed. A redirect is given as it is, no cookies go along, and an answer of more than 8 MB fails. `wait` is in milliseconds, for the connection and for each piece of the answer; 0 stands for 20 seconds. Answers are UTF-8 text. The server need not allow other origins.
- **The page of a server.** `peer_open` puts it over the page of the app, which stays alive. It has its own storage and cookies, which the app cannot read, and it cannot read those of the app or ask the app for anything. They stay for the next time as long as the same server is opened, that is the same address, port and print. Another one finds nothing: its page begins without cookies, cache and storage, and whoever goes back to the first signs in there again. The phone writes `localStorage` to its disk some seconds or minutes later: what a page has stored there shortly before the app is stopped by force may be lost, and in the first visit then all goes, so one signs in again. A page that empties `localStorage` itself after it has loaded, as some do when one signs out, loses the rest too at the next start of the app, each time. A cookie that the app's own page has set goes then too; `localStorage` stays. When the system shows the app in two screens, the page of another server in one of them ends the page in the other, and `f` hears why there; and no page opens when the phone cannot note whose it is, as with a full storage. Links to others open in the browser after a touch; the browser view counts one for five seconds, also for a link that a script presses. The server sees the `app id` and the version at the end of its `User-Agent`. Back goes back in it, and from its first page to the app, unless `peer_back` decides.
- **What that page can reach.** Pictures, `fetch`, redirects and WebSockets to another address or port are refused, with one exception: where another port of the same address shows the same certificate, redirects and WebSockets arrive, with the cookies of this page, since cookies know no ports. **WebRTC and WebTransport are not:** the browser view of Android has no setting that closes them, and in the trial both reached another port. `<link rel=preconnect>` opened a connection to another port as well, on Android 16 and not on 13. Whether the names of other servers are looked up was not tried. So the program behind the page can send what it knows to others, and can try the devices in the network of the phone. Accept only a program that you would also install.
- **Finding a server.** `peer_find` tries the 254 addresses that begin as the phone's own does, in every network that it is in, without the mobile one; `wait` is for each, and 0 stands for 450 ms, which makes about 3 seconds. It says where something answers, not what: ask each with `peer_look`.
- **Hearing a server.** Many programs send a few words to everybody in their network every second or two. `peer_hear(4000, 0, (from, text) => ...)` listens at that port by UDP, for `wait` milliseconds: 0 stands for 4 seconds, and a minute is the most. `f` gets the address of the sender and the text, once for each different one, up to 256 of them and up to 32 from one address, of up to 8 KB each. It hears what comes by every network that the phone is in, also by the mobile one or a VPN, and from programs on the phone itself. At the end it gets `""` and `""`, or why the phone could not listen. Anybody there can send such words, and under a false address: take them as a hint where to look, never as proof of who it is.
- **Files.** `<input type='file'>` in this page works as in that of the app, and with `app allow downloads` what the server sends as a file is saved, under the same certificate. Leaving the page stops what is still coming, within a second or two.
- **Nobody else is trusted.** Such an app trusts no authority, so it goes together neither with `app allow internet` nor with `app server`.
- **Elsewhere,** in a page of the web and in an app without the line, every answer has the status 0 and says so.
