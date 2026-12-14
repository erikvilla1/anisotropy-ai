import { test } from "node:test";
import assert from "node:assert/strict";
import { changeFails, FAILS_NEXT, shownHeading } from "../lib/cad-change";
import { bannedIn } from "../lib/studio-copy";

test("a change the part cannot be made with says so in its heading and names the next step (site check cad-repair-shape#20, #23)", () => {
  assert.equal(shownHeading("repair", changeFails({ state: "pass" })), "Shown over the repair");
  assert.equal(shownHeading("wing", changeFails({ state: "incomplete" })), "Shown over the wing");
  assert.equal(shownHeading("part", changeFails(null)), "Shown over the part");
  for (const part of ["part", "wing", "repair"]) {
    const heading = shownHeading(part, changeFails({ state: "fail" }));
    assert.equal(heading, `Shown, but the ${part} can't be made with it`);
    assert.ok(heading.length <= 60, "a heading of 60 characters at most (the site check)");
  }
  assert.match(FAILS_NEXT, /further change.*Ignore/);
  assert.deepEqual(bannedIn(FAILS_NEXT), []);
});
