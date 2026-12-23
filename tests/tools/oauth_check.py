"""std/oauth through the site of examples/signin.lych, with a false provider and a false device.

    python tests/tools/oauth_check.py                    about a minute
    python tests/tools/oauth_check.py --only token,keys
    python tests/tools/oauth_check.py --site PATH        examples/signin.lych built before
    python tests/tools/oauth_check.py --check            the site in the interpreter that looks up
                                                         every access to memory; Linux

The provider tells one lie at a time: in each field of the token, its header, its signature, the
discovery document and the keys; it is slow, cut short, too long, and changes its keys. States,
codes and cookies are used again and mixed up. The device lies in each field that a passkey has,
and its answers are damaged at random. Signatures and certificates of keys come from minitls.py;
when PyJWT is here, it reads the same tokens. Exit status 1 when a check fails.
"""
import argparse
import base64
import hashlib
import http.client
import http.server
import json
import os
import random
import re
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import minitls as M  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXE = ".exe" if os.name == "nt" else ""
SITE, ENV, TMP = [], {}, ""
CHECKING = False
checks = failures = 0


def check(what, ok, more=""):
    global checks, failures
    checks += 1
    if not ok:
        failures += 1
        print("FAIL %s: %s" % (what, str(more)[:700]), flush=True)


def b64(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def unb64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


# ---- keys and tokens ----


def raw_signature(der):
    """r and s of a DER signature, 32 bytes each, as tokens have them."""
    n = der[3]
    r, s = der[4:4 + n], der[6 + n:]
    return int.from_bytes(r, "big").to_bytes(32, "big") + int.from_bytes(s, "big").to_bytes(32, "big")


class Key:
    def __init__(self, kid, seed, rsa=0):
        self.kid = kid
        self.alg = "RS256" if rsa else "ES256"
        self.key = M.RsaKey(seed, rsa) if rsa else M.EcKey(seed)

    def sign(self, data):
        s = self.key.sign(data)
        return s if self.alg == "RS256" else raw_signature(s)

    def jwk(self, **more):
        if self.alg == "RS256":
            n = self.key.n
            k = {"kty": "RSA", "n": b64(n.to_bytes((n.bit_length() + 7) // 8, "big")), "e": "AQAB"}
        else:
            k = {"kty": "EC", "crv": "P-256", "x": b64(self.key.q[0].to_bytes(32, "big")), "y": b64(self.key.q[1].to_bytes(32, "big"))}
        return dict(k, kid=self.kid, use="sig", alg=self.alg, **more)


def token(claims, key, header=None, signer=None):
    head = {"alg": key.alg, "kid": key.kid, "typ": "JWT"} if header is None else header
    text = b64(json.dumps(head).encode()) + "." + b64(json.dumps(claims).encode())
    return text + "." + b64((signer or key.sign)(text.encode()))


EC = Key("ec1", "oauth ec")
RSA = Key("rsa1", "oauth rsa", 2048)
OTHER = Key("ec1", "somebody else")


# ---- the provider ----


class Provider:
    """how changes what it says: see the methods. It remembers what it was asked."""

    def __init__(self):
        self.how = {}
        self.keys = [EC, RSA]
        self.signer = EC
        self.codes = {}
        self.fetched = 0
        self.asked = []
        me = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def do_GET(self):
                me.get(self)

            def do_POST(self):
                me.post(self, dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers["Content-Length"])).decode())))

        class Server(http.server.ThreadingHTTPServer):
            def handle_error(self, *a):
                # A site that is gone resets its connections.
                pass

        self.server = Server(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.issuer = "http://127.0.0.1:%d" % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def answer(self, h, data, status=200, what=""):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        how = self.how.get(what + "_way")
        if how:
            return how(h, body)
        h.send_response(status)
        h.send_header("Content-Type", "application/json")
        h.send_header("Content-Length", str(len(body)))
        h.end_headers()
        h.wfile.write(body)

    def places(self):
        d = {"issuer": self.issuer, "authorization_endpoint": self.issuer + "/authorize?tenant=a", "token_endpoint": self.issuer + "/token", "jwks_uri": self.issuer + "/keys", "end_session_endpoint": self.issuer + "/end", "code_challenge_methods_supported": ["S256"], "extra": [1, {"a": None}]}
        d.update(self.how.get("places", {}))
        return {k: v for k, v in d.items() if v is not None}

    def get(self, h):
        path = urllib.parse.urlparse(h.path).path
        if path.endswith("/.well-known/openid-configuration"):
            return self.answer(h, self.how.get("places_raw") or self.places(), what="places")
        if path == "/authorize":
            # For a real browser: a visitor who says yes at once.
            q = self.authorize(self.issuer + h.path)
            h.send_response(303)
            h.send_header("Location", self.asked[-1]["redirect_uri"] + "?" + urllib.parse.urlencode(q))
            h.send_header("Content-Length", "0")
            h.end_headers()
            return
        if path == "/keys":
            self.fetched += 1
            odd = [{"kty": "oct", "k": "AAAA"}, {"kty": 5}, "text", {"kty": "EC", "crv": "P-521", "x": "", "y": "", "kid": "big"}]
            return self.answer(h, self.how.get("keys_raw") or {"keys": odd + [k.jwk() for k in self.keys]}, what="keys")
        if path in ("/user", "/emails"):
            if h.headers["Authorization"] != "Bearer access-1":
                return self.answer(h, {"message": "no"}, 401)
            return self.answer(h, self.how.get(path[1:], {"id": 583231, "login": "octo", "name": None}) if path == "/user" else self.how.get("emails", [{"email": "old@x", "primary": False, "verified": True}, {"email": "octo@example.com", "primary": True, "verified": True}]))
        self.answer(h, {}, 404)

    def authorize(self, url):
        """What happens at the provider's page: gives the query to come back with."""
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
        code = "code-%d" % len(self.asked)
        self.asked.append(q)
        self.codes[code] = q
        return {"code": code, "state": q["state"]}

    def claims(self, q):
        now = int(time.time())
        c = {"iss": self.issuer, "aud": "client one", "sub": "user 7", "iat": now, "exp": now + 300, "nonce": q.get("nonce"), "name": "Ann <b>", "email": "ann@example.com", "email_verified": True}
        c.update(self.how.get("claims", {}))
        return {k: v for k, v in c.items() if v is not None}

    def post(self, h, form):
        # As strict as a good provider.
        who = "Basic " + base64.b64encode(b"client+one:s%3Acret+%25").decode()
        by_form = form.get("client_secret") == "s:cret %"
        if h.headers.get("Authorization") != who and not by_form:
            return self.answer(h, {"error": "invalid_client"}, 401)
        got = {"access_token": "access-1", "token_type": "Bearer", "expires_in": 3600, "refresh_token": "refresh-1"}
        q = self.codes.pop(form.get("code"), None)
        if q is None:
            return self.answer(h, {"error": "invalid_grant", "error_description": "<script>"}, 400)
        if form["grant_type"] != "authorization_code" or form["redirect_uri"] != q["redirect_uri"]:
            return self.answer(h, {"error": "invalid_grant"}, 400)
        if b64(hashlib.sha256(form["code_verifier"].encode()).digest()) != q["code_challenge"]:
            return self.answer(h, {"error": "invalid_grant"}, 400)
        c = self.claims(q)
        make = self.how.get("token") or (lambda c: token(c, self.signer))
        got["id_token"] = make(c)
        got.update(self.how.get("got", {}))
        self.answer(h, {k: v for k, v in got.items() if v is not None}, self.how.get("status", 200), "token")


# ---- the site and its visitors ----


class Site:
    def __init__(self, provider, **env):
        # A free port may be taken by another program of this machine before the site has it.
        # Then the site ends, and what answers there is not ours.
        for _ in range(10):
            self.port = free_port()
            self.base = "http://localhost:%d" % self.port
            self.folder = tempfile.mkdtemp(dir=TMP)
            self.log = open(os.path.join(self.folder, "log"), "w+b")
            e = dict(ENV, SITE=self.base, ISSUER=provider.issuer, CLIENT_ID="client one", CLIENT_SECRET="s:cret %", PORT=str(self.port), WEB_KEY="k" * 40, **env)
            self.p = subprocess.Popen(SITE, cwd=self.folder, env=e, stdout=self.log, stderr=self.log)
            if self.starts():
                return
            self.close()
        raise RuntimeError("the site does not start: " + self.said())

    def starts(self):
        for _ in range(400):
            time.sleep(0.05)
            if self.p.poll() is not None:
                return False
            try:
                if "data-passkey" in Visitor(self).get("/passkey.js", timeout=5)[2]:
                    return self.p.poll() is None
            except (OSError, http.client.HTTPException):
                pass
        return False

    def said(self):
        with open(self.log.name, "rb") as f:
            return f.read().decode("utf-8", "replace")

    def close(self):
        self.p.kill()
        self.p.wait()
        self.log.close()


def free_port():
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Visitor:
    """A browser that keeps cookies and follows nothing."""

    def __init__(self, site):
        self.site = site
        self.cookies = {}
        self.host = "localhost:%d" % site.port
        # One connection, as a browser has: Windows takes a second or more for some new ones when
        # there are many in a row.
        self.line = None

    def ask(self, method, path, body=None, headers=None, timeout=60):
        h = {"Host": self.host, "Cookie": "; ".join("%s=%s" % x for x in self.cookies.items())}
        h.update(headers or {})
        try:
            if self.line is None:
                raise http.client.NotConnected()
            self.line.request(method, path, body, h)
            r = self.line.getresponse()
        except (http.client.NotConnected, http.client.RemoteDisconnected, ConnectionError):
            # The first question, or the site has closed the connection since the last one.
            self.line = http.client.HTTPConnection("127.0.0.1", self.site.port, timeout=timeout)
            self.line.request(method, path, body, h)
            r = self.line.getresponse()
        text = r.read().decode("utf-8", "replace")
        for line in r.headers.get_all("Set-Cookie") or []:
            name, value = line.split(";")[0].split("=", 1)
            self.cookies[name] = value
        return r.status, r.headers.get("Location", ""), text

    def get(self, path, **kw):
        return self.ask("GET", path, **kw)

    def token(self):
        return re.search(r'data-csrf="([^"]+)"', self.get("/")[2])[1]

    def post(self, path, body=""):
        return self.ask("POST", path, body, {"X-CSRF-Token": self.token(), "Content-Type": "application/json"})

    def question(self, path):
        """What the site asks a device."""
        got = self.post(path)
        if got[0] != 200:
            raise RuntimeError("%s: %s; the site says: %s" % (path, got, self.site.said()[-600:]))
        return json.loads(got[2])

    def who(self):
        m = re.search(r"<h1>Hello (.*?)</h1>\n<p>(.*?)</p>", self.get("/")[2])
        return m and m.groups()


def back(q):
    return "/back?" + urllib.parse.urlencode(q)


def sign_in(site, provider, visitor=None, path="/login"):
    v = visitor or Visitor(site)
    status, to, text = v.get(path)
    if status != 303:
        return v, (status, to, text)
    return v, v.get(back(provider.authorize(to)))


def refused(name, got, want=""):
    status, to, text = got
    check(name, status == 403 and text.startswith("oauth: ") and want in text and "s:cret" not in text and "<" not in text, got)


# ---- parts ----


def flow():
    p = Provider()
    s = Site(p)
    v = Visitor(s)
    status, to, text = v.get("/login?next=/notes%3Fa%3D1%26b%3D2")
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(to).query))
    check("the way to the provider", status == 303 and to.startswith(p.issuer + "/authorize?tenant=a&") and q["response_type"] == "code" and q["client_id"] == "client one" and q["redirect_uri"] == s.base + "/back" and q["scope"] == "openid email profile" and q["code_challenge_method"] == "S256" and len(q["state"]) == 43 and len(q["nonce"]) == 43 and len({q["state"], q["nonce"], q["code_challenge"]}) == 3, to)
    came = p.authorize(to)
    before = dict(v.cookies)
    got = v.get(back(came))
    check("signed in, and on to where the visitor wanted to go", got[:2] == (303, "/notes?a=1&b=2"), got)
    check("the site knows who it is, and escapes it", v.who() == ("Ann &lt;b&gt;", "ann@example.com"), v.who())
    refused("the same answer again", v.get(back(came)), "not known here")
    v.cookies = before
    came2 = dict(came)
    p.codes[came["code"]] = p.asked[-1]
    refused("the same answer with the old cookie and a code that would work", v.get(back(came2)), "not known here")
    # Two tabs, in the other order.
    v = Visitor(s)
    one, two = p.authorize(v.get("/login?next=/one")[1]), p.authorize(v.get("/login?next=/two")[1])
    check("two tabs: the second", v.get(back(two))[:2] == (303, "/two"))
    check("two tabs: the first", v.get(back(one))[:2] == (303, "/one"))
    tabs = [p.authorize(v.get("/login")[1]) for _ in range(4)]
    refused("the oldest of four is forgotten", v.get(back(tabs[0])), "not known here")
    check("the newest of four", v.get(back(tabs[3]))[0] == 303)
    # The answer to somebody else's sign-in: the visitor would be in the attacker's account.
    evil, victim = Visitor(s), Visitor(s)
    theirs = p.authorize(evil.get("/login")[1])
    refused("another browser's answer", victim.get(back(theirs)), "not known here")
    victim.get("/login")
    refused("another browser's answer while a sign-in is under way", victim.get(back(theirs)), "not known here")
    check("nobody is signed in by that", victim.who() is None)
    # A code from one sign-in in another: PKCE and the nonce belong to the first.
    a, b = Visitor(s), Visitor(s)
    qa, qb = p.authorize(a.get("/login")[1]), p.authorize(b.get("/login")[1])
    refused("a code of another sign-in", b.get(back({"code": qa["code"], "state": qb["state"]})), "invalid_grant")
    for name, q, want in [
        ("no state", {"code": "x"}, "not known here"), ("no code", {}, "no code"), ("the visitor said no", {"error": "access_denied"}, "cancelled"),
        ("another error", {"error": "server_error"}, "server_error"), ("an error with markup", {"error": "<script>alert(1)</script>"}, "an unknown reason"),
        ("a code that was never given", {"code": "nothing"}, "invalid_grant"), ("the name of another provider", {"code": "x", "iss": "https://evil.example"}, "another provider"),
        ("a code without end", {"code": "x" * 5000}, "no code"),
    ]:
        v = Visitor(s)
        state = p.authorize(v.get("/login")[1])["state"]
        refused(name, v.get(back(q if name == "no state" else dict(q, state=state))), want)
    v = Visitor(s)
    came = p.authorize(v.get("/login")[1])
    check("its own name", v.get(back(dict(came, iss=p.issuer)))[0] == 303)
    # Open redirects.
    for to in ["https://evil.example/", "//evil.example", "/\\evil.example", "/\t/evil.example", "/\n/evil.example", "\\/evil.example", "javascript:alert(1)", "evil", "", "/" + "x" * 400, " //evil.example"]:
        v, got = sign_in(s, p, path="/login?" + urllib.parse.urlencode({"next": to}))
        check("on to %r" % to[:30], got[:2] == (303, "/"), got)
    status, to, text = v.post("/logout")
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(to).query))
    check("sign-out goes by the provider", status == 303 and to.startswith(p.issuer + "/end?") and q == {"client_id": "client one", "post_logout_redirect_uri": s.base + "/"} and v.who() is None, to)
    check("keys are fetched once", p.fetched == 1, p.fetched)
    check("no error of the program", "error" not in s.said() and "trap" not in s.said(), s.said()[-800:])
    s.close()
    p.close()


def tokens():
    """One lie in the token at a time."""
    p = Provider()
    s = Site(p)
    now = int(time.time())
    flip = lambda t: t[:-10] + ("A" if t[-10] != "A" else "B") + t[-9:]
    secret = lambda k: (lambda d: __import__("hmac").digest(k, d, "sha256"))
    jwk_bytes = json.dumps(EC.jwk()).encode()
    head = {"alg": "ES256", "kid": "ec1"}
    wide = lambda c: ".".join(token(c, EC).split(".")[:2]) + "."
    good = [
        ("RS256", {"token": lambda c: token(c, RSA)}), ("without the name of a key", {"token": lambda c: token(c, EC, {"alg": "ES256"})}),
        ("two readers, and we are the one it is for", {"claims": {"aud": ["other", "client one"], "azp": "client one"}}), ("one reader in a list", {"claims": {"aud": ["client one"]}}),
        ("a clock that is a minute off", {"claims": {"iat": now + 60, "nbf": now + 60}}), ("ended a minute ago", {"claims": {"exp": now - 60}}),
        ("a hash of the access token", {"claims": {"at_hash": b64(hashlib.sha256(b"access-1").digest()[:16])}}),
        ("no address of a mailbox", {"claims": {"email": None}}), ("times with a fraction", {"claims": {"exp": now + 300.5}}),
    ]
    bad = [
        ("signed by somebody else", {"token": lambda c: token(c, OTHER)}, "not signed"), ("one letter of the signature", {"token": lambda c: flip(token(c, EC))}, "not signed"),
        ("one letter of an RSA signature", {"token": lambda c: flip(token(c, RSA))}, "not signed"),
        ("claims changed after signing", {"token": lambda c: (lambda t, u: t[0] + "." + u[1] + "." + t[2])(token(c, EC).split("."), token(dict(c, sub="admin"), OTHER).split("."))}, "not signed"),
        ("alg none", {"token": lambda c: token(c, EC, {"alg": "none"}, lambda d: b"")}, "not accepted"), ("alg None", {"token": lambda c: token(c, EC, {"alg": "None"}, lambda d: b"")}, "not accepted"),
        ("no alg", {"token": lambda c: token(c, EC, {"kid": "ec1"})}, "not accepted"), ("HS256 with the public key", {"token": lambda c: token(c, EC, {"alg": "HS256", "kid": "ec1"}, secret(jwk_bytes))}, "not accepted"),
        ("HS256 with our secret", {"token": lambda c: token(c, EC, {"alg": "HS256"}, secret(b"s:cret %"))}, "not accepted"), ("PS256", {"token": lambda c: token(c, RSA, {"alg": "PS256", "kid": "rsa1"})}, "not accepted"),
        ("the name of a key of the other kind", {"token": lambda c: token(c, RSA, {"alg": "RS256", "kid": "ec1"})}, "not signed"), ("a key that comes with the token", {"token": lambda c: token(c, OTHER, {"alg": "ES256", "kid": "ec1", "jwk": OTHER.jwk(), "jku": "http://evil.example"})}, "not signed"),
        ("an extension that is critical", {"token": lambda c: token(c, EC, dict(head, crit=["b64"], b64=False))}, "not known here"),
        ("a signature of nothing", {"token": wide}, "not signed"), ("a signature of zeros", {"token": lambda c: token(c, EC, head, lambda d: bytes(64))}, "not signed"),
        ("a signature in DER", {"token": lambda c: token(c, EC, head, EC.key.sign)}, "not signed"), ("two parts", {"token": lambda c: "a.b"}, "cannot be read"), ("five parts", {"token": lambda c: "a.b.c.d.e"}, "cannot be read"),
        ("no JSON", {"token": lambda c: "%s.%s.%s" % (b64(b"{"), b64(b"{"), "")}, "cannot be read"), ("claims that are no object", {"token": lambda c: token([1], EC)}, "another provider"), ("no token", {"got": {"id_token": None}}, "cannot be read"), ("a token without end", {"token": lambda c: token(dict(c, x="y" * 70000), EC)}, "cannot be read"),
        ("another issuer", {"claims": {"iss": "https://evil.example"}}, "another provider"), ("no issuer", {"claims": {"iss": None}}, "another provider"), ("our issuer with a slash", {"claims": {"iss": p.issuer + "/"}}, "another provider"), ("issuer in a list", {"claims": {"iss": [p.issuer]}}, "another provider"),
        ("for another site", {"claims": {"aud": "client two"}}, "another site"), ("for nobody", {"claims": {"aud": None}}, "another site"), ("for two, without saying which", {"claims": {"aud": ["client one", "other"]}}, "another site"),
        ("for two, and the other one asked", {"claims": {"aud": ["client one", "other"], "azp": "other"}}, "another site"), ("for us, but another asked", {"claims": {"azp": "other"}}, "another site"), ("an empty list of readers", {"claims": {"aud": []}}, "another site"),
        ("ended", {"claims": {"exp": now - 200}}, "has ended"), ("no end", {"claims": {"exp": None}}, "cannot be read"), ("an end that is a text", {"claims": {"exp": "9999999999"}}, "cannot be read"), ("an end beyond all numbers", {"claims": {"exp": 1e300}}, "cannot be read"),
        ("made tomorrow", {"claims": {"iat": now + 86400}}, "time to come"), ("not yet good", {"claims": {"nbf": now + 86400}}, "time to come"), ("no beginning", {"claims": {"iat": None}}, "cannot be read"),
        ("the nonce of another", {"claims": {"nonce": "x" * 43}}, "another sign-in"), ("no nonce", {"claims": {"nonce": None}}, "another sign-in"), ("no visitor", {"claims": {"sub": None}}, "cannot be read"), ("an empty visitor", {"claims": {"sub": ""}}, "cannot be read"),
        ("a visitor that is a number", {"claims": {"sub": 7}}, "cannot be read"), ("a visitor without end", {"claims": {"sub": "x" * 300}}, "cannot be read"), ("the hash of another access token", {"claims": {"at_hash": "x" * 22}}, "do not belong"),
        ("no access token", {"got": {"access_token": None}}, "no token"), ("another kind of token", {"got": {"token_type": "mac"}}, "no token"), ("an error with status 200", {"got": {"error": "temporarily_unavailable"}}, "temporarily_unavailable"), ("status 500", {"status": 500}, "status 500"),
        ("a redirect in place of tokens", {"token_way": lambda h, b: (h.send_response(307), h.send_header("Location", p.issuer + "/token"), h.send_header("Content-Length", "0"), h.end_headers())}, "status 307"),
    ]
    for name, how in good:
        p.how = how
        v, got = sign_in(s, p)
        check("token: " + name, got[0] == 303 and v.who() is not None, got)
    for name, how, want in bad:
        p.how = how
        v, got = sign_in(s, p)
        refused("token: " + name, got, want)
        check("token: %s: nobody is signed in" % name, v.who() is None)
    # A mailbox that the provider has not checked is not shown to the site.
    for value in (False, None, "false", 1):
        p.how = {"claims": {"email_verified": value}}
        v, got = sign_in(s, p)
        check("a mailbox with email_verified %r" % value, v.who() == ("Ann &lt;b&gt;", ""), (got, v.who()))
    check("wrong tokens do not fetch the keys again and again", p.fetched <= 3, p.fetched)
    check("no error of the program", "error" not in s.said() and "trap" not in s.said(), s.said()[-800:])
    s.close()
    p.close()
    try:
        import jwt
    except ImportError:
        print("no PyJWT here: its reading of our tokens is left out")
        return
    c = {"iss": "i", "aud": "a", "sub": "s", "iat": now, "exp": now + 100}
    for k in (EC, RSA):
        check("PyJWT reads a token of " + k.alg, jwt.decode(token(c, k), jwt.PyJWK(k.jwk()).key, algorithms=[k.alg], audience="a", issuer="i") == c)


def documents():
    """Lies in the discovery document and in the keys: each with a site of its own."""
    small = Key("small", "oauth small", 1024)
    cases = [
        ("another issuer", {"places": {"issuer": "https://evil.example"}}, "letter by letter"), ("no issuer", {"places": {"issuer": None}}, "cannot be read"),
        ("a page without https on another machine", {"places": {"authorization_endpoint": "http://evil.example/a"}}, "without https"), ("tokens over ftp", {"places": {"token_endpoint": "ftp://x/a"}}, "without https"),
        ("a script as the page", {"places": {"authorization_endpoint": "javascript:alert(1)"}}, "without https"), ("keys without address", {"places": {"jwks_uri": None}}, "cannot be read"),
        ("a line break in an address", {"places": {"authorization_endpoint": "https://a.example/\r\nSet-Cookie: x=y"}}, "no address"),
        ("no JSON", {"places_raw": b"<html>"}, "cannot be read"), ("a document without end", {"places_raw": b" " * 700000 + b"{}"}, "too long"),
        ("cut in the middle", {"places_way": lambda h, b: (h.send_response(200), h.send_header("Content-Length", str(len(b))), h.end_headers(), h.wfile.write(b[:50]), setattr(h, "close_connection", True), h.connection.shutdown(2))}, "connection closed"),
    ]
    for name, how, want in cases[:3] if CHECKING else cases:
        p = Provider()
        p.how = how
        s = Site(p)
        status, to, text = Visitor(s).get("/login")
        check("document: " + name, status == 500 and want in s.said() and "trap" not in s.said(), (status, to, s.said()[-300:]))
        # The next question is asked anew, and the site works once the provider does.
        p.how = {}
        check("document: %s: well again" % name, sign_in(s, p)[1][0] == 303)
        s.close()
        p.close()
    keys = [
        ("a key of 1024 bits", {"keys": [small.jwk()]}, small, "no key"), ("a point that is on no curve", {"keys": [dict(EC.jwk(), y=EC.jwk()["x"])]}, EC, "not signed"),
        ("a key for encryption", {"keys": [dict(EC.jwk(), use="enc")]}, EC, "no key"), ("a key for another alg", {"keys": [dict(RSA.jwk(), alg="PS256")]}, RSA, "no key"),
        ("an exponent of 1", {"keys": [dict(RSA.jwk(), e="AQ")]}, RSA, "no key"), ("no keys", {"keys": []}, EC, "no key"), ("keys that are no list", {"keys": 5}, EC, "cannot be read"),
        ("text", b"hello", EC, "cannot be read"), ("an answer that is only opened", b"[" * 100000, EC, "cannot be read"),
    ]
    for name, raw, signer, want in keys[:3] if CHECKING else keys:
        p = Provider()
        p.how = {"keys_raw": raw}
        p.signer = signer
        s = Site(p)
        refused("keys: " + name, sign_in(s, p)[1], want)
        s.close()
        p.close()


def keys():
    """Keys that change."""
    p = Provider()
    s = Site(p)
    check("before", sign_in(s, p)[1][0] == 303)
    p.keys = [Key("ec2", "new ec"), RSA]
    p.signer = p.keys[0]
    check("a new key with a new name", sign_in(s, p)[1][0] == 303)
    check("the keys were asked for once more", p.fetched == 2, p.fetched)
    p.keys = [Key("ec3", "newer ec")]
    p.signer = p.keys[0]
    refused("another change within half a minute", sign_in(s, p)[1], "not signed")
    for _ in range(10):
        sign_in(s, p)
    check("asked for not more often than every half minute", p.fetched == 2, p.fetched)
    s.close()
    p.close()
    p = Provider()
    s = Site(p)
    sign_in(s, p)
    p.keys = [Key("ec1", "same name")]
    p.signer = p.keys[0]
    check("a new key with the old name", sign_in(s, p)[1][0] == 303)
    s.close()
    p.close()


def slow():
    """Answers that are cut at every place, that come a byte now and then, or never."""
    if CHECKING:
        return
    p = Provider()
    s = Site(p)
    size = [0]

    def cut_at(n):
        def way(h, b):
            size[0] = len(b)
            h.send_response(200)
            h.send_header("Content-Length", str(len(b)))
            h.end_headers()
            h.wfile.write(b[:n])
            h.wfile.flush()
            h.close_connection = True
            try:
                h.connection.shutdown(2)
            except OSError:
                pass
        return way
    n, wrong = 0, []
    while n == 0 or n < size[0]:
        p.how = {"token_way": cut_at(n)}
        v, got = sign_in(s, p)
        if got[0] != 403 or not got[2].startswith("oauth: "):
            wrong.append((n, got))
        n += 23
    check("tokens cut after %d places of %d bytes" % (n // 23, size[0]), not wrong and size[0] > 300, wrong[:2])

    def drip(h, b):
        try:
            h.send_response(200)
            h.send_header("Content-Length", str(len(b)))
            h.end_headers()
            for x in b:
                h.wfile.write(bytes([x]))
                h.wfile.flush()
                time.sleep(0.3)
        except OSError:
            pass
    for name, way in (("a byte now and then", drip), ("never", lambda h, b: time.sleep(25))):
        p.how = {"token_way": way}
        t = time.time()
        v, got = sign_in(s, p)
        check("an answer that comes " + name, got[0] == 403 and "timed out" in got[2] and time.time() - t < 14, (got, time.time() - t))
    p.how = {}
    check("and the next one is well", sign_in(s, p)[1][0] == 303)
    s.close()
    p.close()


# ---- the device ----


def cbor(x):
    def head(kind, n):
        for size, low in ((0, 0), (1, 24), (2, 25), (4, 26), (8, 27)):
            if (size == 0 and n < 24) or (size and n < 1 << (8 * size)):
                return bytes([kind << 5 | (n if size == 0 else low)]) + (n.to_bytes(size, "big") if size else b"")
    if isinstance(x, int):
        return head(0, x) if x >= 0 else head(1, -1 - x)
    if isinstance(x, bytes):
        return head(2, len(x)) + x
    if isinstance(x, str):
        return head(3, len(x.encode())) + x.encode()
    if isinstance(x, list):
        return head(4, len(x)) + b"".join(map(cbor, x))
    return head(5, len(x)) + b"".join(cbor(k) + cbor(v) for k, v in x.items())


class Device:
    def __init__(self, seed="device", rsa=False):
        self.key = Key("", seed, 2048 if rsa else 0)
        self.id = hashlib.sha256(seed.encode()).digest()
        self.count = 0

    def cose(self):
        k = self.key.key
        if self.key.alg == "RS256":
            return {1: 3, 3: -257, -1: k.n.to_bytes(256, "big"), -2: b"\x01\x00\x01"}
        return {1: 2, 3: -7, -1: 1, -2: k.q[0].to_bytes(32, "big"), -3: k.q[1].to_bytes(32, "big")}

    def data(self, how, flags, more=b""):
        self.count = how.get("count", self.count + 1)
        return hashlib.sha256(how.get("site", "localhost").encode()).digest() + bytes([how.get("flags", flags)]) + struct.pack(">I", self.count) + how.get("more", more)

    def client(self, v, options, kind, how):
        c = {"type": kind, "challenge": options["challenge"], "origin": "http://" + v.host, "crossOrigin": False}
        c.update(how.get("client", {}))
        return json.dumps({k: x for k, x in c.items() if x is not None}).encode()

    def create(self, v, options, how=None):
        how = how or {}
        client = self.client(v, options, "webauthn.create", how)
        auth = self.data(how, 0x45, bytes(16) + struct.pack(">H", len(self.id)) + self.id + how.get("key", cbor(self.cose())))
        whole = how.get("whole") or cbor({"fmt": "none", "attStmt": {}, "authData": auth})
        self.handle = options["user"]["id"] if "user" in options else None
        return self.answer(how, clientDataJSON=b64(client), attestationObject=b64(whole))

    def get(self, v, options, how=None):
        how = how or {}
        client = self.client(v, options, "webauthn.get", how)
        auth = self.data(how, 0x05)
        sig = how.get("key", self.key).key.sign(auth + hashlib.sha256(client).digest())
        return self.answer(how, clientDataJSON=b64(client), authenticatorData=b64(auth), signature=b64(how.get("sig", sig)), userHandle=how.get("handle", self.handle))

    def answer(self, how, **response):
        response.update(how.get("response", {}))
        return json.dumps(dict({"rawId": b64(self.id), "response": response}, **how.get("answer", {})))


def passkeys():
    p = Provider()
    s = Site(p)

    def add(v, d, how=None):
        return v.post("/passkey/add", d.create(v, v.question("/passkey/new"), how))

    def use(d, how=None, v=None):
        v = v or Visitor(s)
        return v, v.post("/passkey/login", d.get(v, v.question("/passkey/ask"), how))

    def no(name, got, want):
        check("passkey: " + name, got[0] == 403 and got[2].startswith("passkey: ") and want in got[2], got)
    ann, got = sign_in(s, p)
    check("passkey: signed in", got[0] == 303, (got, s.said()))
    options = ann.question("/passkey/new")
    check("passkey: the question", options["rp"]["id"] == "localhost" and options["authenticatorSelection"]["userVerification"] == "required" and [x["alg"] for x in options["pubKeyCredParams"]] == [-7, -257] and len(options["challenge"]) == 43 and options["user"]["id"] != "1", options)
    check("passkey: only for those who are signed in", Visitor(s).post("/passkey/new")[0] == 404)
    phone, laptop = Device("phone"), Device("laptop", True)
    for d, name in ((phone, "ES256"), (laptop, "RS256")):
        check("passkey: added, " + name, add(ann, d)[:2] == (303, "/"))
        v, got = use(d)
        check("passkey: signs in, " + name, got[:2] == (303, "/") and v.who() == ("Ann &lt;b&gt;", "ann@example.com"), got)
        v, got = use(d, {"handle": None})
        check("passkey: a device that does not say the account, " + name, got[0] == 303, got)
    p.how = {"claims": {"sub": "user 8", "name": "Bob", "email": None}}
    bob, _ = sign_in(s, p)
    pad = Device("pad")
    check("passkey: another account", add(bob, pad)[0] == 303 and use(pad)[0].who() == ("Bob", ""))
    mine = phone.handle, phone.count
    no("the same one twice", (403, "", "passkey: " + add(bob, phone)[2]), "here already")
    phone.handle, phone.count = mine
    # A device that never counts.
    still = Device("still")
    add(ann, still, {"count": 0})
    check("passkey: a count that stays 0", use(still, {"count": 0})[1][0] == 303 and use(still, {"count": 0})[1][0] == 303)
    other = Key("", "another key")
    lies = [
        ("another page", {"client": {"origin": "https://evil.example"}}, "another site"), ("our name with something before it", {"client": {"origin": "http://evil" + ann.host}}, "another site"), ("https in place of http", {"client": {"origin": "https://localhost"}}, "another site"),
        ("another question", {"client": {"challenge": "x" * 43}}, "not the one to our question"), ("no question", {"client": {"challenge": None}}, "cannot be read"), ("the wrong kind", {"client": {"type": "webauthn.other"}}, "not the one to our question"),
        ("from a frame in another page", {"client": {"crossOrigin": True}}, "another site"), ("for another site", {"site": "evil.example"}, "another site"),
        ("nobody there", {"flags": 0x44}, "did not check"), ("nobody recognized", {"flags": 0x41}, "did not check"), ("copied, and said to be fixed", {"flags": 0x55}, "cannot be read"),
        ("no JSON", {"answer": {"response": 5}}, "cannot be read"),
    ]
    for name, how, want in lies:
        for kind in ("add", "use"):
            h = dict(how)
            if kind == "use" and "flags" in h:
                h["flags"] &= ~0x40
            keep = phone.count
            no("%s: %s" % (kind, name), add(ann, Device("new"), h) if kind == "add" else use(phone, h)[1], want)
            phone.count = keep
    for name, how, want in [
        ("another key signs", {"key": other}, "signature is wrong"), ("no signature", {"sig": b""}, "signature is wrong"), ("a signature of zeros", {"sig": bytes(70)}, "signature is wrong"),
        ("the count goes back", {"count": 1}, "went back"), ("the count stays", {"count": phone.count}, "went back"), ("another account", {"handle": pad.handle}, "another account"),
        ("one that is not known", {"answer": {"rawId": b64(b"nobody")}}, "not known here"), ("the name of another one", {"answer": {"rawId": b64(pad.id)}}, "another account"), ("bytes behind the data", {"more": b"x"}, "cannot be read"),
        ("another one, without an account", {"answer": {"rawId": b64(pad.id)}, "handle": None}, "signature is wrong"),
    ]:
        if name == "the count stays":
            how = {"count": phone.count}
        elif "count" not in how:
            how = dict(how, count=phone.count + 1)
        keep = phone.count
        no("use: " + name, use(phone, how)[1], want)
        phone.count = keep
    bad_keys = [
        ("a point on no curve", {1: 2, 3: -7, -1: 1, -2: b"\1" * 32, -3: b"\2" * 32}, None), ("Ed25519", {1: 1, 3: -8, -1: 6, -2: bytes(32)}, "not accepted"), ("a key of 1024 bits", {1: 3, 3: -257, -1: b"\xff" * 128, -2: b"\1\0\1"}, "cannot be used"),
        ("half a key", {1: 2, 3: -7, -1: 1, -2: bytes(32)}, "cannot be used"), ("another curve", {1: 2, 3: -7, -1: 2, -2: bytes(32), -3: bytes(32)}, "not accepted"),
    ]
    for name, key, want in bad_keys:
        d = Device(name)
        got = add(ann, d, {"key": cbor(key)})
        if want:
            no("add: " + name, got, want)
        else:
            check("passkey: %s never signs in" % name, use(d)[1][0] == 403)
    deep = b"\x81" * 200 + b"\0"
    for name, how in [
        ("nothing", {"whole": b"\xa0"}), ("no object", {"whole": b"\0"}), ("lists in lists", {"whole": b"\xa1\x67attStmt" + deep}), ("a length beyond all", {"whole": b"\xa1\x68authData\x5b\x7f" + b"\xff" * 7}), ("a length below zero", {"whole": b"\xa1\x68authData\x5b" + b"\xff" * 8}),
        ("a list of all numbers", {"whole": b"\xa1\x67attStmt\x9b\0\0\xff\xff\xff\xff\xff\xff"}), ("without a length", {"whole": b"\xbf\xff"}), ("no key", {"flags": 5, "more": b""}), ("the data twice", {"whole": b"\xa2" + 2 * (cbor("authData") + cbor(bytes(37)))}),
        ("another credential than it says", {"answer": {"rawId": b64(b"other")}}), ("extensions that are none", {"flags": 0xC5}), ("a key with a name twice", {"key": b"\xa2\1\2\1\2"}),
    ]:
        no("add: " + name, add(ann, Device("odd"), how), "cannot be read")
    # The same answer again, with the cookie from before.
    v = Visitor(s)
    options = v.question("/passkey/ask")
    said, before = phone.get(v, options), dict(v.cookies)
    csrf = {"X-CSRF-Token": v.token(), "Content-Type": "application/json"}
    check("passkey: once", v.ask("POST", "/passkey/login", said, csrf)[0] == 303)
    v.cookies = before
    no("twice", v.ask("POST", "/passkey/login", said, csrf), "nothing was asked")
    # A question for one thing answered with the other.
    v, _ = sign_in(s, p)
    o = v.question("/passkey/new")
    no("a new one where one was to be used", v.post("/passkey/login", phone.get(v, o)), "for adding one")
    o = v.question("/passkey/ask")
    o["user"] = {"id": "x"}
    no("used where a new one was to be made", v.post("/passkey/add", Device("mix").create(v, o)), "for signing in")
    # Damage.
    rnd = random.Random(3)
    n, strange = 30 if CHECKING else 400, []
    whole = cbor({"fmt": "none", "attStmt": {"x": [1, "a", {"b": b"c"}]}, "authData": Device("dmg").data({}, 0x45, bytes(16) + struct.pack(">H", 32) + Device("dmg").id + cbor(Device("dmg").cose()))})
    for i in range(n):
        b = bytearray(whole)
        for _ in range(rnd.choice([1, 1, 3])):
            at, k = rnd.randrange(len(b) + 1), rnd.randrange(4)
            if k == 0:
                b[at:at + 1] = rnd.randbytes(1)
            elif k == 1:
                del b[at:at + rnd.randrange(1, 9)]
            elif k == 2:
                b[at:at] = rnd.randbytes(rnd.randrange(1, 9))
            else:
                b[at:at + 1] = bytes([rnd.choice([0, 0x5B, 0x7F, 0x9B, 0xBB, 0xFF])])
        got = ann.post("/passkey/add", Device("dmg").create(ann, ann.question("/passkey/new"), {"whole": bytes(b)}))
        if got[0] not in (303, 403) or (got[0] == 403 and not got[2].startswith(("passkey: ", "this passkey"))):
            strange.append((bytes(b).hex(), got))
    check("passkey: %d damaged answers" % n, not strange, strange[:2])
    check("no error of the program", "error" not in s.said() and "trap" not in s.said(), s.said()[-800:])
    s.close()
    p.close()


PARTS = {"flow": flow, "token": tokens, "document": documents, "keys": keys, "slow": slow, "passkey": passkeys}


def main():
    global SITE, ENV, TMP, CHECKING
    p = argparse.ArgumentParser()
    p.add_argument("--site")
    p.add_argument("--check", action="store_true")
    p.add_argument("--only", default=",".join(PARTS))
    p.add_argument("--lychee", default=os.path.join(ROOT, "target", "release", "lychee" + EXE))
    a = p.parse_args()
    ENV = dict(os.environ, LYCHEE_HOST="127.0.0.1")
    source = os.path.join(ROOT, "examples", "signin.lych")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as TMP:
        if a.check:
            CHECKING = True
            ENV["LYCHEE_INTERP"] = "check"
            SITE = [os.path.abspath(a.lychee), "run", source]
        elif a.site:
            SITE = [os.path.abspath(a.site)]
        else:
            SITE = [os.path.join(TMP, "signin" + EXE)]
            subprocess.run([os.path.abspath(a.lychee), "build", source, "-o", SITE[0]], check=True, stdout=subprocess.DEVNULL)
        for name in a.only.split(","):
            t = time.time()
            PARTS[name]()
            print("%s: %.1f s" % (name, time.time() - t), flush=True)
    print("%d checks, %d failed" % (checks, failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
