# ADR-0159: Each account's projects are kept apart in the browser, and the workspace says whose the list is

- Status: Proposed
- Date: 2026-12-02
- Decided by: pending the founder's review | Drafted by: Claude Code
- Related: ADR-0062 part 6 (the server's projects), ADR-0056 (Cloudflare Access), `lib/project-store.ts`, `components/workspace/account.tsx`, `GET /v1/me`
- Area: website, api

## Context

On 2026-12-01 the founder reported that the workspace's "Your projects" list is the same for everyone who uses anisotropy.dev. The server already keeps each project under the signed-in email Access verified and lists only the requester's own (`records.list_projects`, `owns_project`). Two things still share a list:

1. The browser keeps its copy of the projects under one key, `anisotropy.projects.v1`, whoever is signed in, and the workspace merges that copy into the server's list. Anyone who signs in on the same browser sees and opens the last person's projects.
2. With the API's Access settings (`ANISOTROPY_ACCESS_TEAM_DOMAIN`, `ANISOTROPY_ACCESS_AUD`) unset, the API learns no email, and every request's projects are kept under the actor `studio` alone: one list for everyone. Whether they are set on the live Worker is UNVERIFIED from the repository; it is a dashboard setting.

## Options considered

1. Keep the browser's list under one key, and clear it when the account changes: simple, but a person's unsynced projects are lost the moment someone else signs in on the browser.
2. A key per account, named by the email the API returns from a new `GET /v1/me`; the last account noted under `anisotropy.account`: each person's browser list survives the other's sign-in; every read and write already goes through `readProjects` / `writeProjects`, so no caller changes.
3. Read the email from Access's `CF_Authorization` cookie in the page: no request, but Access sets that cookie HttpOnly by default, so the page cannot read it.

## Decision

Option 2. `GET /v1/me` answers `{checked, email}`: whether the API checks a sign-in, and the email Access verified. Every workspace page (`app/workspace/layout.tsx`) asks once; when the email is not the account this browser last noted, the account is noted and the page is loaded again, drawn from that account's own list. The list kept under the old key is never handed to an account, since whose projects it holds cannot be told; with no sign-in checked, the old key stays in use, as before. The workspace's project list says "Signed in as …", or, when the API checks no sign-in, that everyone who opens the site shares the same projects.

## Why (evidence)

`tests/project-store.test.ts` (each account's list kept apart, the old key kept with no sign-in, blocked storage) and `api/tests/test_access.py` (`/v1/me` behind Access with a person's token, a service token and none; with Access off). A browser check against the static build with the API stubbed showed a list kept before accounts not shown to the account signed in, and the warning with no sign-in checked. On the live site: UNVERIFIED.

## Consequences

A person's projects kept only in the browser before this change stay under the old key and are no longer listed once the API names their account; those on the server are listed as before. If the live API turns out to check no sign-in, setting the two Access secrets is the fix, and the projects kept before then have no email and need giving to an owner.

## How we will know it was wrong

Two people signed in with different emails on one browser or two still see each other's projects, or a person loses a project they saved on the server.
