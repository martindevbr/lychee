# std/oauth

Sign in with others, for sites on [std/web](web.md): any OpenID Connect provider (Google, Microsoft, Keycloak, Auth0, Okta), GitHub, and passkeys, the lock of the visitor's phone or computer. A whole site with both and no passwords is [examples/signin.lych](../../examples/signin.lych).

```
import "std/web"
import "std/oauth"

// provider := oauth_setup("https://accounts.google.com", id, secret, "https://site.example/back")?

if route(c, "GET", "/login") { return oauth_start(c, provider, c.query["next"] or "/")? }
if route(c, "GET", "/back") {
	user := oauth_finish(c, provider) catch e { return web_text(c, 403, e) }
	web_login(c, user.id)
	return web_redirect(c, user.next)
}
```

```
oauth_setup(issuer str, client str, secret str, back str) !Oauth     asks the provider nothing yet
oauth_start(c Ctx, o Oauth, next str) !Response                      sends the visitor there
oauth_finish(c Ctx, o Oauth) !OauthUser                              what came back, checked
oauth_refresh(o Oauth, user OauthUser) !                             new tokens for user.token
oauth_logout(c Ctx, o Oauth, next str) Response                      ends the session here and there

struct OauthUser {
	id str           issuer and number of the visitor there: the key for a table of users
	email str        "" unless the provider says that it is checked
	name str
	claims str       everything that the provider says, as JSON
	next str         where the visitor wanted to go, always a path of this site
	token str        for calls of the provider's API; ends (seconds since 1970, 0: not said); refresh
}
```

## Setting up

Register the site with the provider: it gives a client id and a secret, and wants the address that visitors come back to, letter by letter the one given to `oauth_setup`. Keep the secret in the environment. `issuer` is the name that the provider gives itself, for instance `https://accounts.google.com`, or for one company at Microsoft `https://login.microsoftonline.com/TENANT/v2.0`; the "common" address for all companies does not work, since its tokens come from another issuer. Addresses need https, but for this machine.

`o.scope` is `openid email profile` at first; `o.params = {"prompt": "select_account"}` adds to the address of the provider's page. For tokens that can be renewed most providers want the scope `offline_access`, Google the parameters `access_type=offline` and `prompt=consent`. An `Oauth` goes to the workers of `http_serve` as any state; they share what was fetched.

**Use `user.id` to recognize people**, not `user.email`: a mailbox can get another owner, and `sub` alone means somebody else at another provider. `oauth_finish` signs nobody in by itself; `web_login` does, with a new session.

**GitHub** is no OpenID provider: `oauth_setup("https://github.com", ...)` knows its addresses. Others of its kind work when `login_url`, `token_url` and `user_url` are set; the visitor is then the `id` or `sub` in the answer of `user_url`.

## What is checked

- **The way back.** `state` belongs to this browser, this provider and this address, is good once and for ten minutes. PKCE (S256) and `nonce` tie the code and the token to the same sign-in. All three come from one random secret in the encrypted session cookie. Three sign-ins may be under way in as many tabs. The provider's name in the answer (RFC 9207) must be right when it is there.
- **The ID token.** Signed with RS256 or ES256, by a list that is ours, with a key of the provider that fits in name, kind and use; RSA of 2048 bits or more. `iss` letter by letter, `aud` and `azp` for us, `exp`, `iat` and `nbf` with two minutes for clocks, `nonce`, `sub`, and `at_hash` when it is there. `none`, HMAC, keys that come inside a token and critical extensions are refused.
- **Keys** are fetched again after an hour, and early when a token does not fit them, at most every 30 seconds. When the provider does not answer, old ones serve for a day.
- **Answers of the provider**: https, no redirects, 10 seconds and 512 KB each. Its texts for errors are not passed on, only codes such as `invalid_grant`.
- **`next`** becomes `/` when it is anything but a path of this site.

## Passkeys

```
passkey_options(c Ctx, user str, name str) Response       the question: to add one to user, or with "" to sign in
passkey_add(c Ctx) !Passkey                               checks the answer; keep what it gives
passkey_check(c Ctx, find fn(str) !?Passkey) !Passkey     finds the one that was kept, checks, gives it with its new count
passkey_script() Response                                 the script for the page

struct Passkey { credential str, user str, key str, site str, count int }      a row: db_insert(db, "passkeys", p)?
```

```
<script src="/passkey.js" defer></script>
<button data-passkey="/passkey/ask" data-send="/passkey/login" data-csrf="{{csrf}}">Use a passkey</button>
<p data-passkey-error></p>
```

The script asks at the first address (`passkey_options`), lets the browser and the device answer, sends that to the second (`passkey_add` or `passkey_check`), and goes where that answer redirects. Both are POST requests. Offer to add one to people who are signed in; `user` is your own name for the account, which the device never sees.

Checked are the question (good once, for ten minutes), the origin and the site, that the device recognized the person (`userVerification` is required), the signature (ES256 or RS256), the account, and the count of devices that count, which finds copies. The attestation of the maker is neither asked for nor looked at. A passkey belongs to the host name of the site, so changing the name makes all of them useless; keep another way in, such as the provider. Browsers offer passkeys only over https and on `localhost`. Behind a proxy that changes `Host` it must send `X-Forwarded-Host`.

## Limits

Only the code flow, with the answer in the address: no `form_post`, which Apple wants for names and mailboxes, no signed or encrypted requests, no encrypted tokens, no EdDSA or PS256. Signing out at the provider does not sign out here by itself (no back-channel logout). When sessions are in the cookie, a used `state` is remembered in memory only: after a restart, within the ten minutes, the provider's own rule that a code is good once is what counts.

## Tests

[tests/oauth.lych](../../tests/oauth.lych) has the signatures of RFC 7515, and a small provider. [tests/tools/oauth_check.py](../../tests/tools/oauth_check.py) runs the example against a false provider that tells one lie at a time (46 in the token, 5 in the answer that brings it, 19 in its documents and keys), answers slowly or cut, and changes its keys, and against a false device with 51 lies and 400 damaged answers. [tests/tools/passkey_browser.py](../../tests/tools/passkey_browser.py) goes the whole way in Chrome or Edge with the browser's own virtual device. No run against a real provider has been made.
