# std/app

One project that is server, page and Android app: accounts, functions of the server called from the page like one's own, live data on every device, and the last data without a network.

```
lychee new app notes                              shared.lych, server.lych, page/page.lych, lychee.mod
lychee dev server.lych                            runs all of it at http://localhost:8080, and builds again after each change
lychee build --target android page/page.lych      the app for the server that lychee.mod names
```

![The shopping list of examples/shopping on a phone: an entry is typed; and started without a network, with three changes that wait](app-phone.png)

## The parts

`shared.lych` has the types and one struct of functions, which server and page import. `server.lych` writes them for the user who has signed in:

```
struct Shop { home fn() !?Home  add fn(str) !  tick fn(int, bool) ! }          // shared.lych

fn add(db Db, user AppUser, text str) ! { ... }                                 // server.lych, and so on for each field

app_serve(App{name: "Shopping", db: db}, user => app_functions[Shop](db, user))?   // in main
```

`app_functions[Shop](db, user)` takes for each field of the struct the function of the program with its name. Before the parameters of the field that function has `db Db`, `user AppUser`, both or neither. One that is missing or does not fit is a compile error with the line to write. The struct can also be written by hand: `Shop{home: () => home(db, user)?, ...}`.

`user.id` and `user.name` come from the session, never from the page. Everything else does come from a page that anybody can change, so check in each function that what it touches belongs to the user. The text of `fail` is shown to the user.

The page:

```
fn main() {
	s := State{}
	shop := app_open[Shop]()
	app_live(() => shop.home()?, h => { s.home = h })
	app_show("Shopping", () => view(s, shop))
}
```

| | |
|---|---|
| `app_open[T]() T` | the functions of the server. Call them only in the function literals given to the following ones |
| `app_live(() => f(x)?, got)` | calls `got` with the result now and whenever it is another one, whoever changed it. The arguments may come from the state: a changed one asks anew |
| `app_later("Add Milk", () => f(x)?)` | the same as `app_do` with a connection; without one the change waits on the device, under this name |
| `app_do(() => f(x)?)` | calls it once, for a button; its error is shown at the bottom of the page |
| `app_then(() => f(x)?, () => ...)` | then does something, such as emptying a field |
| `app_ask(() => f(x)?, got)` | then gets the result |
| `app_show(title, view)` | the page with its header, the form to sign in, and "Offline" when it is |
| `app_words(AppWords{...})` | first of all: what std/app says, in the language of the program |
| `app_user() AppUser`, `app_say(text)`, `app_sign_out()` | who is here; a word at the bottom; the end of the session |

Changing data needs no message to the others: after each commit of the database, whoever made it, the live functions are asked again. In a test of the page `app_open[T]()` gives functions to build the view with; those of the server are tested as they are, with an `AppUser` made by hand and a `db_for_test()?` ([std/db](db.md)).

`App` has `name`, `db`, `port` (8080), `dir` (`"page"`), `closed` (nobody makes an account but `app_add_user(db, name, password)?`), `words` and `web`, the settings of [std/web](web.md): `https: true` behind a proxy, `rate`, `csp`. `http_tls` serves https without a proxy. The tables `app_users`, `app_sessions` and `app_changes` are in your database; `app_users(db)?` gives everybody.

## What to rely on

- **One at a time.** The functions run one after another in the thread of `app_serve`, each in a transaction: when it fails, nothing of it is written. So they need no locks, and **one slow function makes everybody wait**. Mail, AI and other servers belong into a thread: write what is to be done into the database, let the thread do it with the `db` that it was given, and write the result there; the commit brings it to the pages by itself.
- **Live functions only read.** They run in a snapshot, often. The page chooses which function it asks for, so std/db refuses every write of this thread during a live question, for each function of the interface, and the function may start no thread or program, send no message, write no file, use no network and not end the program: also when it takes the error, the page gets one, and the log says why. What the compiler cannot look into is left to you: a function of another library (`extern`), and values that the functions of the server share, a map outside of them for example. Changes that come within a tenth of a second go out together, and only a page whose answer has changed hears of it. Every user's functions are asked for that user, so nobody hears of what he may not see.
- **Once.** A second tap while the first is on its way is the same call. When the connection breaks, the page asks again with the number of the call, and the server gives the answer that it had: nothing is done twice. The server remembers the last 32 calls of a page for ten minutes after it has gone. When it was started anew in between, or the phone slept for longer, nobody knows: the call is not made again, and the page says "The connection broke. Look whether this was saved before you do it again."
- **Without a network** the page starts (from the APK, or in a browser from its own store once it was open there) and shows the last answers of the live functions. A change is refused with "No connection: nothing was changed.", unless the program gave it to `app_later`. What is kept belongs to one user, and goes when he signs out here, when his session ends on the server, or when another one signs in.
- **Sessions** last 90 days since the last use. Signing out ends the session for every copy of its cookie. Pages that are open notice at once. An account that is removed ends them too. "Change password" in the menu, or `app_set_password(db, user_id, password)?` in the program, ends all other sessions of the user (the function: all).
- **Guessing passwords.** In ten minutes: 20 tries from one address, 30 wrong ones for one account from everywhere. Right ones are limited to 60 on devices that are new to him, and to 60 on each device that knows him; changing the password with an open session never is. A device where the user has signed in before (the last five users of it) has a count of its own, so strangers who guess lock him out only on a device that is new to him. An address can make ten accounts in an hour.
- **Errors.** The user reads the text that your code gives to `fail`. What a function of the library reports with `?` may have paths in it: it goes to the log, and the user reads "The server could not do this." To show such an error, catch it and `fail` with words of your own.
- **Limits.** 50 open pages for a user; a page that reads nothing for 30 seconds is disconnected, and the fullest ones when 64 MB wait for all together. They connect again by themselves.
- **Values from the page have their types, and nothing more.** A `Decimal` is checked: it is always a number ([examples/expenses](../../examples/expenses)). Whether it may be below zero, or have three places, is for your function to say. A `Big` made by hand can have parts that no function of the library would give: take it as text and read it with `big_parse` on the server.

## Changes that wait

```
app_later("Add ${text}", () => shop.add(text)?)
s.text = ""
```

Mark with it what still makes sense an hour later: a new line, a tick with its value (`tick(id, true)`, not "the other way round"). Name it so that the user knows what will happen: "Done: Milk", not "Milk".

`app_ahead`, before `app_show`, says what such a change does to the state of the page. std/app runs it at once, and again over each answer of the server and after each start of the page for as long as the change waits, so nobody sees the old state and does it again:

```
app_ahead[Shop](now => {
	now.tick = (id, done) => { for i in s.items { if i.id == id { i.done = done } } }
	now.add = text => { append(s.items, Item{id: -len(s.items), text: text}) }   // the number comes from the server
})
```

It changes only what `app_live` gives: those functions run again first. A change that is refused disappears from the page.

- **Kept on the device** until the server has answered, also when the page is closed. The head of the page says how many wait, and opens a list with their names. When the device has no room, or somebody deletes the data of the browser while the page is open, the user hears it, and without a connection nothing is changed. Names and arguments of what waits, and the last answers, lie readable in the storage of the browser: whoever can use the device unlocked can read them.
- **In order, once.** The order is that of the device, not of its clock; two pages that are open side by side each keep their own. They go one after another, before anything else that the page asks. The server writes the number of each in the same transaction as the change, so one that is sent again, after a lost answer or a new start of the server, does nothing.
- **Refused later.** The `fail` of the function stays at the bottom of the page with the name of the change until the user closes it, also after a new start. The ones after it go on, and it is never done later, from another page of the browser neither.
- **One user.** They are sent only for the user who made them. When the session ends meanwhile, the form says that changes of another user wait, without their names. Whoever signs in there sees and sends nothing of them.
- **Another version.** A change is kept with its types and turned into those of the server that it meets, by the rules below. If they do not fit, it is refused with "This was changed with an older version of the app. Please do it again."

## Another language

English, unless `shared.lych` says something else, for both sides:

```
fn words() AppWords { return AppWords{lang: "pt-BR", name: "Nome", password: "Senha", sign_in: "Entrar"} }
```

with `App{words: words()}` in the server and `app_words(words())` before `app_open` in the page. `lychee doc AppWords` lists all of them with the English; what is left out stays English.

## Older apps

A phone keeps an app that is older than your server. Page and server compare their types when they connect, by name, so these changes of `shared.lych` keep old apps working:

- a new function; a new field in what the server gives; a field in a struct that the page sends, when it is `?T`;
- a new last parameter of a function, when it is `?T`;
- functions, fields and variants in another order; types with other names.

Everything else, such as another type for a field, a function that is gone or has another name, or a new variant of an enum that has no `Unknown`, makes the old app say "This app is older than its server. Update the app to go on." and nothing is decoded wrongly. Changes that wait stay on the device until then. A browser loads the new page by itself. Instead of changing a function, add another one and keep the old until the apps are gone.

`lychee wire release shared.lych 1.0` writes the types of a version that people have into `shared.wire`; from then on the compiler refuses a change that would lock them out (E054), with its line.

## On a phone

`lychee.mod` names the app and its server:

```
app id br.com.example.shopping
app server https://shopping.example.com
```

The app has the files of the page in it and asks this server for everything else. Its page counts as one of that place, `https://name` or `https://name:port` exactly; other places get nothing of it. Only https is taken. `lychee dev` writes `dev.apk` beside it, which has another name on the phone, takes its page from `http://localhost:8080` as it is at the moment, and needs `adb reverse tcp:8080 tcp:8080`. More in [ANDROID.md](../ANDROID.md). With `--target ios` the page comes from the server whole: [IOS.md](../IOS.md).

## The look

Light and dark, for a phone first, with room for a thumb and for the keyboard. Plain elements look right by themselves: headings, forms, lists, buttons, `<dialog>`. Classes: `bar` (a row of a field and a button), `rows` (a list with lines between), `card`, `soft` (less important), `done`, and `button.quiet`. `app_rows(map(s.notes, row), "Nothing here yet.")` is a list of class `rows`, or the text in a card when it is empty. `page/look.css` comes after it, best with other values for the variables `--accent`, `--on-accent`, `--back`, `--card`, `--text`, `--soft`, `--line`. `page/index.html` replaces the whole page around it; `page/icon.png` is its picture.

`app_change_password()` in the page opens the form for the old and the new password.

## Your own server

`app_serve` gives out these files; a server of your own can give the same ones: `app_html`, `app_csp` (the header that keeps foreign scripts out), `app_css`, `app_manifest` and `app_offline` (the service worker).

The example is [examples/shopping](../../examples/shopping): a list for a household, in 1,940 tokens and four files. [examples/expenses](../../examples/expenses) has the money of a group, in 1,470, and [examples/booking](../../examples/booking) the rooms of a house with a filter, a form and a screen for each booking, in 3,520.
