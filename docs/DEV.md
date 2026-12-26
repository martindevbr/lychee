# lychee dev

`lychee dev main.lych [arguments]` runs a program and starts it anew when its files change. A page that is open in the browser loads again by itself. While there is an error, the last good version goes on, and the error stands in the terminal and over the page until it is repaired.

```
$ lychee dev main.lych
lychee dev: built in 31 ms
lychee dev: http://localhost:8080
main.lych:12:9 E010 unknown name 'totl' | fix: did you mean `total`?
lychee dev: the last good version goes on
lychee dev: built in 29 ms, starting anew
```

For scripts and agents:

```
lychee dev --wait main.lych          waits until the files as they are now are built and run. Exit code 0, or 1 with the errors
                                     on standard error, or 2 when no `lychee dev` runs for this file. --json gives the state below
curl localhost:8080/__lychee_dev.json
{"ok":false, "version":"...", "serial":7, "building":false, "running":true, "code":null, "ports":[8080],
 "errors":[{"file":"main.lych", "line":12, "col":9, "code":"E010", "message":"...", "fix":"..."}], "text":"main.lych:12:9 E010 ..."}
```

`ok` is about the files as they are now, `running` about whether any version runs. `code` is the exit code of a program that has ended. `?after=SERIAL` answers once the state is another, or after 25 seconds.

- **No request fails during a restart.** `lychee dev` has the port that the program asks for, on this machine only, and passes on what comes there; the program gets a port of its own. Requests that come while a new version starts wait for it. The old version is asked to stop first, finishes its requests (2 seconds at most) and ends, so that two never have the same database open.
- **What starts it anew:** the `.lych` files of the program, below its directory and in its packages, and files that it takes in with `embed`. When the build gives the same program, as after a change of a comment, nothing is started. A changed `.html`, `.css`, `.js` or `.svg` that the program reads while it runs only loads the page again. Directories called `target`, `build`, `dist` and `node_modules`, and names that begin with a dot, are left out.
- **A version that ends with an error before it opens its port** is no good version: its words are shown like an error, and the last good one starts again.
- **A handler that fails** answers 500 as always; under `lychee dev` the page says why, with the trace.
- **Built programs have nothing of this.** `lychee dev` builds with another version of one small file of `std/http`. The script that loads the page again is added on the way to the browser, and only to what the browser opens as a page: what `fetch` and `curl` get is what the program sent. Streams and WebSockets go through as they come.
- **Programs for the browser** ([std/ui](modules/ui.md)): those that lie beside the server or below it, files with `import "std/ui"` and a `main` with `mount`, are built with it after each change, to `NAME.wasm` and `NAME.js` beside them (where the page asks for them; both can go into `.gitignore`), and their errors are shown in the same way. `lychee dev tasks.lych` with such a program itself serves the files beside it on port 8080 or the next free one, with a page of its own when there is no `index.html`; there is no server behind it then. Served are all files beside it and below that a page may need: `.html`, `.css`, `.js`, `.wasm`, pictures, `.woff2`, `.json` and `.txt`, but no names that begin with a dot. A `NAME.js` that somebody wrote is not overwritten: that is an error with its fix.
- **A program without a server** runs, and runs again after a change.
- What the program had in memory is gone after a restart; a `std/db` stays. The standard input of the program is empty.
- It answers under `localhost` and `127.0.0.1` only, with 403 under any other name, so that no page from elsewhere can read the program or its errors. `LYCHEE_HOST=0.0.0.0 lychee dev main.lych` opens the port for other devices too: then also any address of numbers, a name without a dot and names in `.local`.
- Not passed on, only started anew: servers with https, and those of `std/net` and UDP, which open their ports themselves.
