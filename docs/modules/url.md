# std/url

```
struct Url { scheme str, host str, port int, path str, query str, fragment str }
url_parse(s str) !Url
url_text(u Url) str
url_encode(s str) str                   percent-encodes everything except A-Z a-z 0-9 - _ . ~
query_parse(query str) map[str]str      decoded keys and values
query_text(values map[str]str) str      encoded, in the map's order
```

`url_parse` reads `scheme:[//host[:port]]path[?query][#fragment]`. The scheme is made lower case. The other parts are kept as written and not decoded; `query` and `fragment` do not include the `?` and `#`. `port` is 0 when absent. An IPv6 host keeps its brackets. A URL with no `//` after the scheme, such as `mailto:ann@example.com`, has an empty host and the rest in `path`. A relative URL, user information (`name:password@`), spaces and control characters are errors. A host is required except for `file:`. Between the brackets of an IPv6 host only hex digits, colons (at least one) and dots are accepted, then optionally `%` and a zone name; the address itself is not checked, so `[1:2]` passes. Errors name the position: `url: invalid port at position 9`.

`url_text` writes `//` when there is a host or a port, or the scheme is `file` and the path is empty or starts with `/`, and leaves out an empty query or fragment. For a parsed URL it returns the same text, except for the lower-case scheme, the empty parts it drops (an empty query, fragment or port), a port written with leading zeros, and `file:/path`, which comes back as `file:///path`. `file:a/b` stays `file:a/b`. It does not check a `Url` built by hand: a path that does not start with `/` after a host, or one that starts with `//` without a host, gives a text that reads back differently.

`url_encode` writes `%XX` with capital hex digits and works byte by byte, so non-ASCII text becomes its UTF-8 bytes. A space is `%20`.

`tests/tools/diff_url.py` compares these functions with Python's `urllib.parse`, and `tests/tools/diff_template.py` checks std/template against a second implementation of the rules above.

`query_parse` ignores one leading `?` and empty pieces, turns `+` and `%XX` into the bytes they stand for (a `%` not followed by two hex digits stays), gives a key without `=` the value "", and keeps the first value of a repeated key, as `query_get` in std/http does. `url_decode` and `query_get` are in std/http. The two differ on unusual keys: `query_get` compares the key as it is written in the query, before decoding it, and does not see a key without `=`, so for `first+name=x` or `flag&a=1` use `query_parse`.
