# An app for Android

A program for a page ([std/ui](modules/ui.md) or [std/js](modules/js.md)) becomes an app:

```
lychee build --target android notes.lych       writes notes.apk, signed, ready to install
adb install notes.apk                          puts it on a phone that is connected for debugging
```

To build it nothing else is needed: no Android SDK and no Java. `adb` is a program of Google, in the [SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools), one zip file without an installation; some Linux distributions have it as the package `adb`. In the phone, turn on USB debugging (Settings, About phone, seven touches on the build number, then Developer options), and say yes when it asks whether it trusts the computer. A small app is about 36 KB. It needs Android 7 (2016), with a System WebView of version 97 (January 2022) or later, which phones get as an update. On an older one the app says so and links to the update.

This is a whole app. The file is `tasks.lych`, and beside it stands `lychee.mod` with the two lines `app id br.com.example.tasks` and `app name Tasks`:

```
import "std/phone"
import "std/ui"

struct State { tasks []str  text str }

fn keep(s State) { js_call("localStorage.setItem", ["tasks", join(s.tasks, "\n")]) }

fn add(s State) {
	if trim(s.text) != "" { append(s.tasks, trim(s.text)) }
	s.text = ""
	keep(s)
}

fn done(s State, task str) {
	s.tasks = filter(s.tasks, t => t != task)
	phone_buzz("yes")
	keep(s)
}

fn main() {
	s := State{tasks: filter(split(js_call("localStorage.getItem", ["tasks"]), "\n"), t => t != "")}
	mount("#app", () => html("<h1>Tasks</h1>
		<input value=${s.text} oninput=${v => { s.text = v }}> <button onclick=${() => add(s)}>Add</button>
		<ul>${map(s.tasks, t => html("<li>${t} <button onclick=${() => done(s, t)}>Done</button></li>"))}</ul>
		<button onclick=${() => phone_share("Tasks", join(s.tasks, "\n"))}>Share</button>"))
}
```

`lychee build --target android tasks.lych` writes `tasks.apk`. [examples/shopping](../examples/shopping) is a larger one: a shopping list for a household, with its server and accounts.

An app shows the page of the program in the browser view of the system. The page is as in [std/ui](modules/ui.md#the-page): `mount("#app", ...)` fills it, and what `println` prints stands below. The button and the gesture for back go back in the page first (`set_place`), then leave the app.

## What the app is called and may do

Lines of `lychee.mod`, in the directory of the program or above it. Each may be left out, but choose the `id` before others get the app, because it can never change:

```
version 1.2.3                     must grow with each version that users get
app id br.com.example.notes       the name by which Android knows it; without it lychee.app.notes
app name My notes                 what stands below the picture
app icon icon.png                 a PNG, 192 by 192; without it a lychee
app color #fff4e0 #20180c         behind the page and the bars of the system, by day and at night; one colour is for both, without it white
app files page                    a directory that goes into the app; index.html in it is the page
app server https://example.com    the server of a page of std/app
app text fixed                    letters keep the size that the page gives them
app screen full landscape         no bars of the system, and held sideways; or `portrait`; each word may stand alone
app receive text images files     other programs may share these with it, with [std/phone](modules/phone.md)
app link my-notes                 links to my-notes://... open the app
app allow internet                may ask other servers
app allow notifications           may show notifications, with [std/notify](modules/notify.md), when the user agrees
app allow downloads               its page may give files to the user, who chooses the place
app allow location                may ask where the phone is, when the user agrees, with [std/phone](modules/phone.md)
app allow camera                  its page may show what the camera sees, when the user agrees
app allow microphone              its page may hear, when the user agrees
app allow background              may work now and then while it is closed, with [std/phone](modules/phone.md)
app allow peers                   speaks to servers whose certificate a person has accepted, with [std/peer](modules/peer.md)
```

Without these lines an app has no permission at all. Each `app allow` but `downloads` brings the permissions for its thing and no others; `app server` and `app allow peers` bring that for the internet. Sharing, a screen that stays on and a touch that the hand feels need none ([std/phone](modules/phone.md)).

- **Files.** Only the directory that `app files` names goes into the app, with all below it. Names that begin with a dot, and `.key`, `.pem`, `.p12`, `.pfx`, `.p8`, `.der`, `.jks`, `.bks`, `.keystore`, `.ppk` and `.mobileprovision`, stay out, and so does every file with a private key in it as PEM text, whatever its name, and the key of the app itself; the build says which. It does not know a key in another form under another name. A link may lead to a file of the same directory, not out of it. Everybody who has an app can read all that is in it: put no passwords there.
- **The size of letters.** Who has chosen larger letters for the whole phone sees them in the app too. `app text fixed` turns that off, for a page that has a zoom of its own; leave it out otherwise.
- **A page of your own** needs `<div id="app"></div><script src="notes.js"></script>` and a line `<meta name="viewport" content="width=device-width, initial-scale=1">`. The page that Lychee writes in its place has a strict Content-Security-Policy. Write `prefers-color-scheme` rules for the night, which the phone sets. With `std/js` that allows `new Function`.
- **Other places.** `request("GET", "data.json", ...)` reads a file of the app. A server elsewhere needs `app allow internet`, https, and an answer that allows other origins (`Access-Control-Allow-Origin: https://app.lychee.invalid`). A link to another site opens in the browser.
- **Without `app allow internet`**, `app server` or `app allow peers` the phone gives the app no network at all: no request, name or connection leaves it, whatever scripts are in the page. What is left is the address of a link (https, http, mailto, tel; by a touch, `location` or `window.open`), which another program opens with all that it says. Such a link opens within three seconds after a touch or a press of Enter, the space bar or the middle of a cross of keys, once for each; a script can use such a touch too. (The browser view itself counts a touch for five seconds; the app does not go by that.) Without one the app shows the place by itself, below it the address, and asks. While the question stands nothing opens, the touch that answers it is none for the page, and for a minute after the answer there is no other question: a link then does nothing but a line in the log. It is the same on [iOS](IOS.md), where every key counts. What the user gives away by a question of the system, to share or to save, goes where the user says.
- **Files and pictures.** `<input type='file'>` opens the choice of files of the phone; with `accept='image/*'` or `video/*` it offers the camera too, and with `capture` the camera at once. That needs no permission. `js_ask("box.files.0.text", [], r => ...)` reads what was chosen in the field with the id `box`; ask `box.files.length` before, because who leaves without a choice empties the field. When the phone needs the memory while the camera is open, it may end the app: the page begins anew then, without the picture. With endings in `accept`, as `.csv`, all files are shown. A chosen file is what its giver says it is: read it, but do not open it as a page of yours.
- **The live camera and the microphone** are for a script of your page, as in a browser: `navigator.mediaDevices.getUserMedia({video: true})` with `app allow camera`, `{audio: true}` with `app allow microphone`. A single picture needs neither: the field above takes it. In an app with `app allow camera` the system opens the camera for such a field only after the user has agreed to the live one.
- **Giving a file to the user** needs `app allow downloads`, and no permission: the system asks where to put it. A program makes a file with a link, `html("<a download='list.csv' href=${"data:text/csv,${url_encode(text)}"}>Save</a>")`, which works in a browser too; up to 1 MB; the type is `text/plain`, `text/csv`, `application/json`, or `application/octet-stream` for all others. A script of your own can give more with a link to a `blob:` address, which it has to keep until the file is written. What the app's server, or the server of `peer_open`, sends as an attachment goes from the connection to the file, with the cookies of the page and however long it is. When the user puts it in the place of another file and it breaks off half way, the old content is already gone.
- **Links that open the app.** With `app link my-notes` a link to `my-notes://add?text=x`, on a page or in a QR code, opens the app, or brings it to the front, and `place_now()` ([std/ui](modules/ui.md)) is `/add?text=x`. Anybody can write such a link, and another app can take the same word: ask the user before you do what it says, and put no secrets in it. In an app with this line or `app receive`, a touch on the picture of the app ends what stands over its page, such as an open choice of files: Android has one screen for such an app.
- **Games.** `app screen full` gives the page the whole screen: a swipe from the edge shows the bars for a moment, and the page goes under the camera and the keyboard too, so keep what matters inside `env(safe-area-inset-top)` and its like, with `viewport-fit=cover` in the line for the viewport of your page. On tablets Android 16 may leave out `landscape` and `portrait`. Sound begins without a touch in every app. WebGL 2 is there; WebGPU depends on the phone, so ask for `navigator.gpu`. `touch-action: none` on the board keeps the view from scrolling under the fingers.
- **A server of its own** ([std/app](modules/app.md)). With `app server` the page stands at the address of the server: the app answers for the files that it has, and the server for all others, with its cookies. `lychee dev` writes `dev.apk`, the same app for `http://localhost`, to try it on a phone at the cable.
- **What it keeps.** `localStorage` stays when the app is closed and updated, and goes when it is removed. Nothing of an app goes into a backup or to a new phone, the sessions with a server neither.

## The key

Android takes an update only when it is signed with the key of the version before. The first build makes one key for all apps of a user, says so, and keeps it in `%LOCALAPPDATA%\lychee\android.key` on Windows and in `~/.lychee/android.key` elsewhere. **Keep a copy of this file in a safe place, and out of every repository: without it nobody can update your apps, and with it anybody can.** A key that is there is never replaced: when it cannot be read, the build stops. `LYCHEE_ANDROID_KEY` names another file, for a build machine or a trial. The file holds a certificate and a P-256 key as PEM text, so other tools read it, and a pair from elsewhere works too: P-256, or RSA of 2048 bits or more. An app that others built until now goes on with its key: `keytool -importkeystore -srckeystore app.jks -destkeystore app.p12 -deststoretype pkcs12`, then `openssl pkcs12 -in app.p12 -nodes -out app.pem`, and `LYCHEE_ANDROID_KEY=app.pem`, with the same `app id` and a higher `version`. Keep app.pem as safe as the first file.

The same program with the same key gives the same bytes. The signature is that of scheme v2 and v3.

## Getting it to people

- **To try it out:** `adb install notes.apk`, with USB debugging turned on in the phone. This way stays open for every app.
- **From a site of yours, or by message:** Since 30 September 2026 certified phones in Brazil, Indonesia, Singapore and Thailand ask that the maker of an app is [registered with Google](https://developer.android.com/developer-verification); more countries follow in 2027. An app of an unregistered maker installs there only with `adb`, or after a longer way through the settings with a day of waiting. No signature changes that: who gives apps to others registers, and names the `id` of the app and its key there. (As of 25 December 2026; read the page before you plan.)
- **What Google Play asks of the app itself** is there: it is made for Android 16 (API level 36), which Google Play wants since 31 August 2026, and it has no machine code, so the rule about memory pages of 16 KB changes nothing. (As of 1 January 2027.)
- **Google Play** takes new apps only as bundles: `lychee build --target android notes.lych -o notes.aab`. Google makes the APKs of it and signs them with a key that it keeps. The bundle has the signature of another key, which has to be RSA: the first bundle makes it, `android-upload.key` beside the other one, or the file that `LYCHEE_UPLOAD_KEY` names, which has to be there. Google can exchange a lost one. A phone that has the app from your own APK cannot update it from Google Play, because the keys differ: remove it first. An account there costs once, and new personal accounts have to show a trial with some testers before the app is for everybody: see [Google's page](https://support.google.com/googleplay/android-developer/answer/9842756) and the console.

## Where it was tried

On emulators of Android 13 and 16, by the programs in `tests/tools` that begin with `android`; no real phone so far. On emulators of Android 7 and 10, whose browser view is too old, only the page that says so was seen. Work in the background was started there by hand (`adb shell cmd jobscheduler run -f ID 1`): when the system itself starts it, and that it comes back after a restart of the phone, was not seen. WebGPU was not there on the emulators.

## What is not there yet

Programs run as WebAssembly, in the browser view. `run` and `test` do not take `--target android`: use `--target wasm`, which is the same program.
