# Putting the early-access page in front of the hosted site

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
 and http.request.uri.path ne "/favicon.ico")
```

Then: URL redirect, type Static, URL `https://anisotropy.dev/early-access`, status 302, do not preserve the query string.

## 5. Check

In a private window:

- `https://anisotropy.dev` and `https://anisotropy.dev/about` both land on the early-access page.
- "Developer" shows Cloudflare's sign-in, and after it the home page opens.
- `https://anisotropy.dev/api/healthz` is still refused without a sign-in.

Signed in, in an ordinary window: the site and the workspace work as before.

A program that reaches the site with the service token (the check after a deploy, the site-check robot) carries no cookie at first, so this rule answers its page requests too. Both ask `GET /api/version` with the token first, which the rule leaves alone, and go on with the cookie Access answers with (ADR-0114 amendment 5, ADR-0138 amendment 5). If Access is ever set to give service tokens no cookie, both say so; the way out is then one more exception in the rule's expression, for a request that carries the `CF-Access-Client-Id` header. Access still checks the token, so the exception lets nobody in.

On anisotropy.dev Access gives the token no cookie (2026-12-01, ADR-0114 amendment 6): the check then warns and still runs its coupon job, and the robot sets up no page. To let both read pages, add this line inside the rule's expression, before the closing bracket, and save:

```
 and not any(lower(http.request.headers.names[*])[*] eq "cf-access-client-id")
```

The rule then passes a request that carries the token's header on to Access, which checks the token as before; a visitor who sends the header without a valid token gets Access's sign-in instead of the early-access page. The line's syntax was written from memory of Cloudflare's rules language and is UNVERIFIED; the dashboard checks an expression when it is saved and refuses one it cannot read.

## The sign-in screen

Optional, and for looks only. Zero Trust > Reusable components > Custom pages > Access login page > Manage: the organization's name, the logo's address (a file under `https://anisotropy.dev/assets/brand/`, public since step 3), the two lines of text and the background colour. The heading "Log in to ..." is the name of the main Access application. The layout and the address of the screen are Cloudflare's.

## To undo

Disable the redirect rule, then delete the bypass application. The site is then as it was.
