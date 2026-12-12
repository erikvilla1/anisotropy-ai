# Putting the early-access page in front of the hosted site

> Since ADR-0228 (proposed, 2026-12-12) the early-access list is gone and `/early-access` shows the home page. Step 1 (the Resend key) no longer applies. Steps 3 and 4 are still what stands in Cloudflare until `public-site.md` is done.

What to set in Cloudflare once the code of ADR-0145 is deployed. Do the steps in this order: until step 4 nothing changes for a visitor, and each step can be undone by deleting what it made.

## 1. The Resend key

1. In Resend, make an API key that may write contacts.
2. In the repository: `npx wrangler secret put RESEND_API_KEY`, and paste the key when asked. Never put it in a file.

## 2. Deploy

Deploy as `hosted-deploy.md` says. Signed in, open `https://anisotropy.dev/early-access` and check the page; leave an address of your own and find it in Resend's contacts.

## 3. Let the page through Access

Zero Trust > Access > Applications > Add an application > Self-hosted.

- Name: `Anisotropy early access (public)`.
- Add four public hostnames, each with domain `anisotropy.dev` and one of these paths: `early-access`, `_next`, `assets/brand`, `favicon.ico`.
- Policy: action **Bypass**, include **Everyone**.

Leave the existing application as it is. Check in a private window: `https://anisotropy.dev/early-access` opens without a sign-in, and `https://anisotropy.dev/about` still shows Cloudflare's sign-in.

## 4. Send visitors without a session to the page

The domain `anisotropy.dev` > Rules > Redirect Rules > Create rule > custom filter expression:

```
(http.host eq "anisotropy.dev"
 and not http.cookie contains "CF_Authorization"
 and not starts_with(http.request.uri.path, "/early-access")
 and not starts_with(http.request.uri.path, "/_next/")
 and not starts_with(http.request.uri.path, "/assets/brand/")
 and not starts_with(http.request.uri.path, "/api/")
 and not starts_with(http.request.uri.path, "/cdn-cgi/")
 and http.request.uri.path ne "/login"
 and http.request.uri.path ne "/favicon.ico"
 and not any(http.request.headers.names[*] eq "cf-access-client-id"))
```

Then: URL redirect, type Static, URL `https://anisotropy.dev/early-access`, status 302, do not preserve the query string.

## 5. Check

In a private window:

- `https://anisotropy.dev` and `https://anisotropy.dev/about` both land on the early-access page.
- "Developer" shows Cloudflare's sign-in, and after it the home page opens.
- `https://anisotropy.dev/api/healthz` is still refused without a sign-in.

Signed in, in an ordinary window: the site and the workspace work as before.

A program that reaches the site with the service token (the check after a deploy, the site-check robot) carries no cookie at first, so this rule answers its page requests too. Both ask `GET /api/version` with the token first, which the rule leaves alone, and go on with the cookie Access answers with (ADR-0114 amendment 5, ADR-0138 amendment 5). If Access is ever set to give service tokens no cookie, both say so; the way out is then one more exception in the rule's expression, for a request that carries the `CF-Access-Client-Id` header. Access still checks the token, so the exception lets nobody in.

On anisotropy.dev Access gives the token no cookie (2026-12-01, ADR-0114 amendment 6), so the expression above ends with one more exception, for a request that carries the `CF-Access-Client-Id` header:

```
 and not any(http.request.headers.names[*] eq "cf-access-client-id")
```

The rule then passes a request that carries the token's header on to Access, which checks the token as before; a visitor who sends the header without a valid token gets Access's 401 instead of the early-access page. The founder saved this line on 2026-12-04 at 18:18 UTC. Checked from outside the same minute: a plain `GET /` still redirects to `/early-access`, and a `GET /` with a dummy `CF-Access-Client-Id` header gets 401 from Access. That the service token now reads pages is UNVERIFIED until the next run of the deploy check or the site-check robot with the real token.

The test is on the header's name in the case the client sent it. Over HTTP/2 every name is lower case; over HTTP/1.1 it is as the client wrote it. Checked 2026-12-04 with a dummy value: `CF-Access-Client-Id` over HTTP/1.1 is still redirected to `/early-access`, while `cf-access-client-id` over HTTP/1.1 and either over HTTP/2 get Access's 401. The site-check robot's Chromium speaks HTTP/2, so it passes. Python's `urllib` speaks HTTP/1.1 and title-cases every name (`Cf-Access-Client-Id`), so the deploy check (`scripts/check-hosted.py`) sends the token's two names in lower case; with them a dummy token gets Access's 401 on anisotropy.dev, not the redirect. Any other program that sends the token over HTTP/1.1 must do the same. A test of the name in any case would also do, for example `and not any(lower(http.request.headers.names[*])[*] eq "cf-access-client-id")`; that form is UNVERIFIED, and the dashboard refuses an expression it cannot read.

## The sign-in screen

Optional, and for looks only. Zero Trust > Reusable components > Custom pages > Access login page > Manage: the organization's name, the logo's address (a file under `https://anisotropy.dev/assets/brand/`, public since step 3), the two lines of text and the background colour. The heading "Log in to ..." is the name of the main Access application. The layout and the address of the screen are Cloudflare's.

## To undo

Disable the redirect rule, then delete the bypass application. The site is then as it was.
