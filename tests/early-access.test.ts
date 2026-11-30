// The early-access list's pure decisions (ADR-0145): what the Worker makes of a visitor's email, and what it tells them.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

import { EMAIL_MAX, JOINED, JOIN_PATH, RESEND_CONTACTS, joinAnswer, readJoin, resendRequest } from "../worker/early-access";
import { isAppPath, isBarePath } from "../lib/site-nav";

test("an address is trimmed and lower-cased, and anything that is not an address is refused in words", () => {
  assert.deepEqual(readJoin({ email: "  Ada@Example.COM " }), { kind: "email", email: "ada@example.com" });
  assert.deepEqual(readJoin({ email: "a.b+c@sub.example.co" }), { kind: "email", email: "a.b+c@sub.example.co" });
  for (const bad of [null, "x", 7, [], {}, { email: "" }, { email: "   " }, { email: 5 }]) assert.equal(readJoin(bad).kind, "refuse", JSON.stringify(bad));
  for (const bad of ["ada", "ada@", "@example.com", "ada@example", "ada@@example.com", "ada@exa mple.com", "ada@example.c", "a,b@example.com", "<ada@example.com>", `${"a".repeat(EMAIL_MAX)}@example.com`]) {
    const read = readJoin({ email: bad });
    assert.equal(read.kind, "refuse", bad);
    assert.match((read as { detail: string }).detail, /email address/);
  }
});

test("a form whose hidden field is filled is dropped, whatever its address", () => {
  assert.deepEqual(readJoin({ email: "ada@example.com", company: "Acme" }), { kind: "drop" });
  assert.deepEqual(readJoin({ email: "ada@example.com", company: "  " }), { kind: "email", email: "ada@example.com" });
});

test("the address goes to Resend's contacts with the Worker's key, and nowhere else", () => {
  const { url, init } = resendRequest("ada@example.com", "re_test");
  assert.equal(url, RESEND_CONTACTS);
  assert.equal(new URL(url).host, "api.resend.com");
  assert.equal(init.method, "POST");
  assert.equal(init.headers.Authorization, "Bearer re_test");
  assert.deepEqual(JSON.parse(init.body), { email: "ada@example.com", unsubscribed: false });
});

test("a taken address and one already on the list are answered alike; a failure says to try again", () => {
  assert.deepEqual(joinAnswer(200), { status: 200, detail: JOINED });
  assert.deepEqual(joinAnswer(201), { status: 200, detail: JOINED });
  assert.deepEqual(joinAnswer(409), { status: 200, detail: JOINED });
  assert.equal(joinAnswer(422).status, 400);
  for (const failed of [401, 403, 429, 500, 503]) assert.equal(joinAnswer(failed).status, 503, String(failed));
});

test("the Worker runs first for the list's path, which lies under the public page's, and the page stands alone", () => {
  const config = readFileSync(join(process.cwd(), "wrangler.jsonc"), "utf8");
  assert.ok(config.includes(`"${JOIN_PATH}"`), "wrangler.jsonc runs the Worker first for the path");
  assert.ok(JOIN_PATH.startsWith("/early-access/"));
  assert.ok(!config.includes("re_"), "no Resend key in the configuration");
  for (const bare of ["/early-access", "/early-access/", "/login"]) assert.equal(isBarePath(bare), true, bare);
  for (const other of ["/", "/about", "/workspace", "/early-access/join"]) assert.equal(isBarePath(other), false, other);
  assert.equal(isAppPath("/early-access"), false);
});
