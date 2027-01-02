# An app for iPhone and iPad

The program and the `lychee.mod` that give an app for [Android](ANDROID.md) give one for iOS:

```
lychee build --target ios notes.lych                  notes.app, for the simulator of a Mac, which takes it as it is
lychee build --target ios notes.lych -o notes.ipa     for a phone, when your certificate from Apple signs it
```

Nothing else is needed to build, on Windows and Linux too: no Mac, no Xcode. The app needs iOS 16 (2022) or later. Only the simulator has run one so far, with iOS 18.5, 26.2 and 26.5 (`.github/workflows/ios.yml`); **no real iPhone has,** and nothing older than 18.5.

An app shows the page of the program in the browser view of the system, WKWebView, around a program for ARM64 that `lychee` writes too. The program itself runs as WebAssembly there.

## lychee.mod

The lines are those of [ANDROID.md](ANDROID.md#what-the-app-is-called-and-may-do) and mean the same. What is different:

- **`app id`** may have no `_` on iOS, so that becomes `-`: `br.com.example.my_notes` is `br.com.example.my-notes` there. Apple has to know the name that the build prints.
- **`app server`**: the page comes from the server, whole, since a browser view of iOS lets no app answer for an https address. Nothing of `app files` goes into the app then. Without a connection the app says so and offers to try again.
- **`app allow internet`**: a server elsewhere has to allow the origin `lychee://app`, or `*`. On Android it is `https://app.lychee.invalid`.
- **Without that line** the page reaches nothing but the files of the app, also when it is one of your own (`app files`) with other scripts in it: requests, pictures, frames, forms, WebSockets, beacons, workers and downloads are refused by rules that the browser view takes before it loads the page, and when it does not take them, the app says that it cannot show its page. iOS has no such permission for an app, so this is weaker than on Android: it does not cover WebRTC, nor names: the phone may ask a name server where one is (`dns-prefetch`), and when a script presses a link, WebKit connects to the place, without a request, before the app can refuse. A name can itself carry data (`secret.example.com`), unseen and as often as the page likes. A link to another site opens in the browser, with all that its address says, within three seconds after a touch and once for each; a script can use such a touch too. Without one the app shows the place and the address and asks the user, and for a minute after the answer it asks no more.
- **`app allow peers`** ([std/peer](modules/peer.md)), **`app receive`** and **`app allow background`** ([std/phone](modules/phone.md)) are not there yet: the build stops and says so. For both systems keep two directories, or write the line only for the build that takes it.
- **`app allow location`**: the system asks the user once, and the browser view asks once more for the page.
- **`app allow camera`** and **`app allow microphone`** give the page a stream (`getUserMedia`); the system asks the user the first time. `<input type="file">` needs neither.
- **`app screen full`** hides the bar at the top and lets the stroke at the bottom fade; the page keeps clear of the camera itself, as on Android. `landscape` and `portrait` hold on an iPad too.
- **`app text fixed`** changes nothing: letters in a page do not follow the size that is set in the phone.
- **`app icon`** is brought to the sizes of iOS, and the day's `app color` fills its holes. The best is one of 192 by 192 or more. An interlaced PNG is refused.
- **`app link`**: a `#` in such a link is `%23` in the place that the page sees.

## What an app does

- **Back** is a stroke from the left edge of the screen: it goes back in the page (`set_place`). iOS has no button for it, so show one on deeper pages.
- **Links** to other sites open in the browser, `mailto:` and `tel:` in their programs. Other schemes are refused.
- **The keyboard** makes the page smaller, and the page keeps clear of the bars and the camera. iOS enlarges the page when somebody touches a field with letters under 16 pixels, so give fields `font-size: 16px` or more.
- **Files and pictures**: `<input type="file">` offers the photos, the camera and the files.
- **Giving a file to the user** needs `app allow downloads`; the system asks for the place.
- **Notifications** ([std/notify](modules/notify.md)): the system asks the user once, and later only the settings of the phone change the answer. It keeps at most 64 that are still to come. `notify_touched` gets the one that was touched.
- **What [std/phone](modules/phone.md) has here**: sharing a text or a file, the place, a screen that stays on, a touch that the hand feels, and `phone_front`. `phone_can` says so for each; `phone_received` and `phone_background` do nothing, and the build says when a program uses them. The simulator has no camera and shows neither a touch nor a screen that stays on, so nobody has seen these three.
- **What it keeps.** `localStorage` stays when the app is closed and updated, and goes when it is removed.
- **What the page writes to the console**, and its errors, are in the log of the system: `xcrun simctl launch --console-pty booted ID` shows them.

## In the simulator

On a Mac with Xcode, with a simulator that runs: `xcrun simctl install booted notes.app` and `xcrun simctl launch booted br.com.example.notes`. An app that was built on Windows first needs `chmod +x notes.app/app` there.

## On a real iPhone, and in the App Store

Apple lets a phone start only what somebody in its [developer program](https://developer.apple.com/programs/) has signed, which costs a yearly fee. Once:

1. Make a key and a request for a certificate, which needs no Mac: `openssl req -new -newkey rsa:2048 -nodes -keyout ios.key -out ios.csr -subj "/CN=My name"`.
2. At developer.apple.com, under Certificates: make one of the kind "Apple Development", for your own phones, or "Apple Distribution", for the App Store, with `ios.csr`. Download `ios.cer`.
3. Under Identifiers: register the name of the app. Under Devices: your phone, for trials. Under Profiles: make one for both with the certificate, and download `notes.mobileprovision`.
4. Put the key, the certificate and that of Apple above it ([WWDR G3](https://www.apple.com/certificateauthority/)) into one file:

```
openssl x509 -inform der -in ios.cer > ios.crt
openssl x509 -inform der -in AppleWWDRCAG3.cer > apple.crt
cat ios.key ios.crt apple.crt > ios.pem
```

Then `LYCHEE_IOS_KEY=ios.pem LYCHEE_IOS_PROFILE=notes.mobileprovision lychee build --target ios notes.lych -o notes.ipa` signs the app. The build stops when key, certificates, profile and `app id` do not fit together, or when the certificate or the profile has ended. Of the rights in the profile the app takes only its name, its team, and whether a debugger or TestFlight may have it. **Keep `ios.key` and `ios.pem` out of every repository.** Xcode (Devices and Simulators) or Apple Configurator puts the file on the phone.

Without these two names the `.ipa` is complete but signed by nobody, for tools that sign it themselves.

**The App Store** has not been tried. It wants the picture of an app in a compiled form (`Assets.car`), which `lychee` does not write, and it examines which Xcode has built an app. So for now expect it to refuse the file.

## How it is made

| File | Contents |
|---|---|
| `compiler/commands/ios.lych` | the command, and how the shell is compiled |
| `compiler/ios/shell/` | the shell, a program in Lychee that calls UIKit and WebKit by the Objective-C runtime. Each build compiles it for the phone or the simulator |
| `compiler/ios/app.lych`, `plist.lych`, `icon.lych` | the directory of the app, its Info.plist and its picture |
| `compiler/ios/sign.lych` | the signature |
| `compiler/arm64/macho.lych` | the program file, as for macOS ([MACOS.md](MACOS.md)) |

- **Messages** are `objc_msgSend` declared with the arguments that each has. A `CGRect` by value is four floats in registers of their own, so four `float` do the same. Of results that are structures only a point is asked for, which comes in two such registers, and `NSLog` is the only function with `...`.
- **Files of the page** come by a `WKURLSchemeHandler` from `lychee://app/`, with pieces (`Range`) for films and sounds. That address is a secure one, with storage, `fetch` and streamed WebAssembly.
- **Blocks that the system calls on its own threads**, where no function of Lychee can run, have six instructions as their code (`HOP` in `objc.lych`), which hand the work to the main thread.
- **Tests:** `compiler/ios_tests.lych` reads the files again everywhere. `.github/workflows/ios.yml` lets the tools of Apple read them, and `tests/ios/Trial.swift` uses the app of `tests/ios/app.lych`. `tests/ios/closed` tries many ways out of an app that may not use the internet, once with `app allow internet` to see that the server hears of them, and once without. Not tried: WebRTC. `dns-prefetch`, `window.open` without a touch, and a list of pieces for the player in a `blob:` leave no trace at the server either way.
