// Each browser spec runs in one suite, so CI runs none twice in the same browser and leaves none out (ADR-0114 amendment 10).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readdirSync } from "node:fs";
import calculator from "../playwright.calculator.config";
import site from "../playwright.site.config";
import live from "../playwright.studio-live.config";
import studio from "../playwright.studio.config";

const names = (list: unknown) => [list ?? []].flat() as string[];

test("every browser spec is in exactly one suite", () => {
  const specs = readdirSync("tests/browser").filter((f) => f.endsWith(".spec.ts"));
  assert.ok(specs.length > 30);
  for (const spec of specs) {
    const suites = [calculator, studio, live].filter((c) => names(c.testMatch).includes(spec)).length + (names(site.testIgnore).includes(spec) ? 0 : 1);
    assert.equal(suites, 1, `${spec} is in ${suites} suites`);
  }
  for (const c of [calculator, studio, live]) for (const name of names(c.testMatch)) assert.ok(specs.includes(name), `${name} is named and is not there`);
});
