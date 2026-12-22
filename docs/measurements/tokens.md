# Tokens

The same programs were written in Lychee and in seven popular languages, each in its usual style and using only its standard library. Sources and the counting script are in [docs/tokens](../tokens). The tokenizer is the open `o200k_base`; other models split text differently, so read these as relative sizes.

| Program | Lychee | Python | JavaScript | TypeScript | Java | Go | Rust | C |
|---|---|---|---|---|---|---|---|---|
| Inventory (structs, parsing, errors, optionals, a test) | 296 | 344 (1.16x) | 377 (1.27x) | 411 (1.39x) | 415 (1.40x) | 444 (1.50x) | 441 (1.49x) | 753 (2.54x) |
| HTTP server with three routes | 162 | 252 (1.56x) | 229 (1.41x) | 246 (1.52x) | 470 (2.90x) | 206 (1.27x) | 491 (3.03x) | not written |
| Report: group by city, sort by key, top 3, filter, average | 272 | 286 (1.05x) | 333 (1.22x) | 363 (1.33x) | 370 (1.36x) | 402 (1.48x) | 388 (1.43x) | 681 (2.50x) |
| Blog backend: posts, comments, authors, on a database | 643 | 676 (1.05x) | not written | not written | not written | not written | not written | not written |
| API client: fetch, decode nested JSON, post JSON | 338 | 227 (0.67x) | not written | not written | not written | not written | not written | not written |
| Web app: accounts, sessions, CSRF, uploads, static files, database | 1,380 | 2,934 (2.13x) | not written | not written | not written | not written | not written | not written |

Java has no test framework in its standard library, so its inventory test is a method with `assert` statements, and C's is a function with `assert`. C has no map, so its report searches an array of cities.

For the database the choice was between plain function calls and a small SQL subset. The same blog backend written against a SQL interface ([docs/tokens/blog_sql.txt](../tokens/blog_sql.txt), not implemented) takes 706 tokens, 14% more than with function calls on maps ([blog-0.10.lych](../tokens/blog-0.10.lych), 621), and its database lines alone take 381 tokens against 300 (27% more). SQL text is also checked only when the program runs, while a misspelled `Query` field or a wrong argument is a compile error with a fix. So std/db has no SQL.

Function literals and the generic helpers shortened the Lychee programs: the inventory from 304 to 296 tokens (one summing loop became `sum(map(items, it => it.qty))`), and the report from 387 tokens in the style of version 0.9 (named comparison functions, a helper struct and loops, kept as [report-0.9.lych](../tokens/report-0.9.lych)) to 272. The server has no list processing and did not change. The specification grew from 2,035 to 2,263 tokens to describe them, to 2,940 with the HTTP client, the database, threads and `http_serve`, to 3,119 with typed JSON, to 3,348 with std/web, to 3,542 with modules and packages, and to 3,724 with overflow checks, stack traces and shutdown.

The web app is [examples/app.lych](../../examples/app.lych) without its test ([docs/tokens/app.lych](../tokens/app.lych)) against [docs/tokens/app.py](../tokens/app.py), which does the same with Python's standard library only: `http.server`, `sqlite3`, `hashlib.scrypt`, `hmac`, `http.cookies` and `email` for the uploads. Both hash passwords with scrypt, sign the session cookie, check a CSRF token and the Origin on every POST, send the same security headers, serve the static files with ETag and path checks and send attachments as downloads. The Python side is long mostly because its standard library has no web framework: the session, CSRF and static file code that std/web provides is written out there. Against Flask or Django the gap would be much smaller; those are outside the standard library and were not measured. The routing helper alone: a handler with six routes takes 206 tokens with `route(c, "GET", "/users/:id")` and 319 with the same tests written as `if` conditions on the split path ([routes.lych](../tokens/routes.lych), [routes-if.lych](../tokens/routes-if.lych)).

Two caveats. The Rust server is long because Rust has no HTTP in its standard library, which is a library gap more than a language one; C has none either, and its server was not written. The Java server uses the JDK's `com.sun.net.httpserver` and parses the query by hand. And the specification costs about 3,700 tokens of input per session, so the saving only pays off after the first couple of hundred lines of generated code.
