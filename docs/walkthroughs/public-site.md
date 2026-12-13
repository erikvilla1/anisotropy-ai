# Opening the public site at anisotropy.dev

What to set in Cloudflare once the code of ADR-0228 is deployed, so the home page answers at `https://anisotropy.dev/` itself. Nothing here is needed for a visitor to see the new site: from the first deploy the redirect rule of `early-access.md` sends them to `/early-access`, which is the same page, and the address bar reads `anisotropy.dev`. These steps make `/` a real public address, which search engines and link previews need.

These steps were written from Cloudflare's documentation of Access application paths and have not been run on this account. Each one says what to check before going on. UNVERIFIED until the founder has done them once and filled in the date at the foot.

## What must stay closed

Everything that is the team's: `/workspace`, `/login`, `/api`, `/library`, `/sources`, `/calculator`, `/data`, `/chat` and `/studio`. What becomes public: `/`, `/early-access`, `/contact`, `/_next`, `/assets`, `/favicon.ico`, and the site's 404 page.

## 1. Before anything: delete the unused key

The early-access list is gone, so its key is no longer read: `npx wrangler secret delete RESEND_API_KEY`. The contacts already collected stay in Resend until someone decides what to do with them.

## 2. Narrow the main Access application to the team's paths

Zero Trust > Access > Applications > the main `anisotropy.dev` application > Edit.

Today its one public hostname is `anisotropy.dev` with an empty path, which covers every address. Replace it with one hostname entry per path in the list above (`anisotropy.dev` with path `workspace`, then `login`, `api`, `library`, `sources`, `calculator`, `data`, `chat`, `studio`). Keep its policies as they are.

Access matches a path and everything under it, and where two applications overlap the more specific path wins (Cloudflare One > Access > Policies > Application paths). A path that no application names is not behind Access at all.

While the redirect rule of `early-access.md` step 4 is still on, saving this step changes nothing a visitor sees: the rule still sends a visitor without a session to `/early-access` from every address it does not leave alone.

Check in a private window after saving: `https://anisotropy.dev/login` still shows Cloudflare's sign-in, and `https://anisotropy.dev/api/healthz` is still refused. If either opens, undo the edit (put the empty path back) and stop. Then sign in and open the workspace: a project loads and saves as before, which shows the session made at `/login` is good for `/workspace` and `/api`.

Each page of the site is also exported as a text file beside it (`/workspace.txt`, `/library.txt`), which the path `workspace` may not cover. They hold the page's empty frame and no project data, which comes from `/api`. To close them too, add the same paths with a wildcard (`workspace*`); whether Access reads that as wanted is UNVERIFIED, so check `https://anisotropy.dev/workspace.txt` in a private window.

## 3. Turn off the redirect rule

The domain `anisotropy.dev` > Rules > Redirect Rules > the rule of `early-access.md` step 4 > disable (do not delete it yet).

Check in a private window:

- `https://anisotropy.dev/` opens the home page and stays at `/`.
- `https://anisotropy.dev/early-access` opens and passes on to `/`.
- "Team login", in the last row at the page's foot, shows Cloudflare's sign-in, and after it the workspace opens.
- `https://anisotropy.dev/workspace`, `/library` and `/api/healthz` are refused without a sign-in.

Signed in, in an ordinary window: the workspace works as before.

## 4. Remove what is no longer needed

Delete the bypass application `Anisotropy early access (public)` of `early-access.md` step 3: nothing it let through is behind Access any more. After a week without trouble, delete the disabled redirect rule.

The check after a deploy (`scripts/check-hosted.py`) and the site-check robot reach pages with the service token. Both still work against the narrowed application, because every page they ask for is one of the team's paths or public. That they pass is UNVERIFIED until their next run.

## To undo

Enable the redirect rule again and put the empty path back on the main application. The site is then as it was after the deploy: closed, with the new page shown at `/early-access`.

## Done

Not yet done. When it is, write the date and who did it here, and remove the UNVERIFIED marks that the checks cleared.
