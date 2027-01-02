# std/phone

What a phone has around the page of an app for [Android](../ANDROID.md) and [iOS](../IOS.md): sharing, the place, a screen that stays on, a touch that the hand feels, work while the app is closed. In a browser the same program runs, with what the browser has of it.

```
import "std/phone"

phone_can(what) bool                          whether "share", "buzz", "awake", "place", "receive", "background" is there
phone_share(title, text str)                  offers a text or an address to the other programs of the phone
phone_share_file(name, kind, data str)        the same with a file: "list.pdf", "application/pdf", its bytes
phone_received(f fn(PhoneGift))               f gets what others share with this app: app receive text images files
phone_place(wait int, f fn(PhonePlace))       where the phone is, once: app allow location
phone_follow(f fn(PhonePlace)) int            each time that it has moved, until phone_unfollow(id)
phone_awake(on bool)                          keeps the screen on while the app is in front
phone_buzz(kind)                              "light" for a key, "heavy", "yes" for done, "no" for refused
phone_front(f fn(bool))                       false when the app goes behind another one, true when it is back; the share sheet over it changes nothing
phone_background(minutes int, f fn(fn()))     f runs now and then while the app is closed: app allow background

struct PhonePlace { ok bool  lat, lon float  within float  why str }
struct PhoneGift { text str  files []PhoneFile }
struct PhoneFile { name str  kind str  url str }
```

The words with `app` are lines of `lychee.mod`; the others need none, and no permission.

- **Sharing.** Call it from a handler, because a browser wants a touch before. Nobody says whether the user has chosen a program in the end. A file goes through the page, so it is for some megabytes and not for films.
- **What others share.** With the line, the app stands in the list that other programs show. `f` runs when the app was opened by that, and again for what comes while it is open. When several came before the program asked, `f` runs for each, in their order; one that the other program takes longer than 10 seconds to hand over may come after the next ones. What is shared while eight others are still being read is lost. The `url` of a file works in `<img src=${f.url}>` and in `request("GET", f.url, "", ...)` until the app ends. Only what the line names comes: a text with `text` or `files`, a file with `files` or when its type fits. Any program can send anything, and the name and the type are only what it says. So the address gives the usual types of pictures, sounds and films as they are, and all others, SVG too, as `application/octet-stream`; opened as a page none of them can run a script. Do not put the content into your page as HTML, nor into a `blob:` address with the type in `kind`.
- **The place.** `lat` and `lon` are in degrees, `within` is how far that may be wrong, in metres. The system asks the user at the first call, so call it when somebody wants something that needs it. The user may allow only a rough place, or none: then `ok` is false, and `why` says so. `wait` is in milliseconds, 0 for 20 seconds. It is known only while the app is in front. Two questions at once about the place, or about the camera and the microphone, are answered one after the other; while the system asks about one of these, a question about another of them, or about notifications, is refused at once.
- **Buzz** follows what the user has set for touches in the phone: when those are off, nothing is felt.
- **Front.** A game stops its sound and its clock there. The system may end an app that is behind, so save what matters when `f` gets false.
- **Work while the app is closed.** The system starts the program anew without a screen, at a time that it chooses, not more often than every `minutes`, and never under 15 (the first time may come at once, beside the open app): `main` runs, and `phone_background` calls `f` at once. `f` calls what it gets when it is done, and has a minute for all. It can use `request`, `localStorage` and [std/notify](notify.md), and has no state of the open app. Tried on emulators of Android 13 and 16, where the run was started by hand: that the system starts it at its own time, and again after a restart of the phone, was not seen so far. Phones that save power make it seldom, and an app that the user has stopped in the settings has none until it is opened. Call it in `main`, at each start; 0 minutes end it.

```
phone_background(60, done => {
	request("GET", "https://example.com/news", "", r => {
		if r.ok && r.body != "" { notify("news", "News", r.body) }
		done()
	})
})
```

Long work in an open app belongs into a thread: `spawn` runs it beside the page, also in an app, and a handler may wait for its channel while the page goes on ([WASM.md](../WASM.md#threads)).

On iOS `phone_received` and `phone_background` are not there: `phone_can` says so, they do nothing, and a build with their lines in `lychee.mod` stops ([IOS.md](../IOS.md)).

All of this was tried on emulators of Android 13 and 16, and what iOS has in its simulator, not yet on a real phone ([ANDROID.md](../ANDROID.md#where-it-was-tried)).
