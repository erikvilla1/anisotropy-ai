import { readFileSync } from "node:fs";
import { test, expect, type Page, type Route } from "@playwright/test";
import { bannedIn } from "../../lib/studio-copy";
import { Conversations, ready } from "./conversations-api";
import { pageErrors } from "./page-errors";

/** The flush scarf's conversation (ADR-0243 amendment 3), with the API played from the plans and answers the server wrote for its own tests
 * (api/tests/test_scarf_planner.py, tests/fixtures/planner/scarf-*.json). What the page sends is recorded. */
type Fixture = { proposed: { id: string; ask: string }; shown?: unknown; approved: { scarf: Record<string, unknown> } };
const fixture = (name: string): Fixture => JSON.parse(readFileSync(`tests/fixtures/planner/scarf-${name}.json`, "utf-8"));
type Sent = { ask?: string; scarf?: unknown; about?: string };

async function play(page: Page, names: string[], proposes = true, kept: Conversations | null = null): Promise<{ plans: Sent[]; questions: Sent[]; approvals: boolean[] }> {
  const sent = { plans: [] as Sent[], questions: [] as Sent[], approvals: [] as boolean[] }, waiting = names.map(fixture);
  let now: Fixture | undefined;
  await page.route(/\/v1\/.*/, (route: Route) => {
    const path = new URL(route.request().url()).pathname, post = route.request().method() === "POST";
    const reply = (status: number, body: unknown) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (kept && path.startsWith("/v1/conversations")) { const [status, body] = kept.call("a", route.request().method(), path, route.request().method() === "PUT" ? route.request().postDataJSON() : null); return reply(status, body); }
    if (path === "/v1/workspace/assistant") return reply(200, { proposes, provider: proposes ? "stub" : null, model: null });
    if (path === "/v1/workspace/scarf-plans" && post) { sent.plans.push(route.request().postDataJSON() as Sent); now = waiting.shift(); return now ? reply(200, now.proposed) : reply(503, { detail: "No more in this scenario" }); }
    if (/^\/v1\/workspace\/scarf-plans\/[^/]+\/approve$/.test(path)) { const yes = !!(route.request().postDataJSON() as { confirmed?: boolean }).confirmed; sent.approvals.push(yes); return reply(200, now!.shown && !yes ? now!.shown : now!.approved); }
    if (path === "/v1/workspace/questions") { sent.questions.push(route.request().postDataJSON() as Sent); return reply(200, { run_id: null, writer: "stub", model: "stub", prose: ["A shallower slope spreads the load over more bond."], sources: [], covered: true, withheld: false, reason: null, start: null }); }
    return reply(404, { detail: "not in this scenario" });
  });
  return sent;
}
async function open(page: Page) { await page.goto("/workspace/scarf"); await ready(page); await expect(page.getByTestId("scarf-start")).toBeVisible(); }
async function say(page: Page, text: string) { await page.getByLabel("Message the scarf repair assistant").fill(text); await page.keyboard.press("Enter"); }
/** The engineer's yes to a new statement's values, before which the page has no result (ADR-0243 amendment 8). */
async function agree(page: Page) { await page.getByTestId("scarf-yes").click(); await expect(page.getByTestId("scarf-yes")).toHaveCount(0); }
/** What the line under an answer says of a second 1.5 that is not counted, and of a message that gave no answer. */
const NOT_ALL = /Stated and not counted|Not worked:|Not in these values/, CHECKS = "Check this against what you wrote: if a factor of safety is not named here, state it again.", SECOND = `1.5 ("Use a second factor of safety of 1.5 for heat")`, OUT = `Stated and not counted: ${SECOND}. If it is meant too, the load is lower, and a length longer.`;
const cards = (page: Page) => page.getByTestId("scarf-card");

test("a scarf stated in the opening chat goes to its page and is worked after one yes to its values: its load, what is not checked, its drawing, the loads and its tables", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", pageErrors(errors));
  const sent = await play(page, ["slope"]), { ask } = fixture("slope").proposed;
  await page.goto("/workspace");
  await page.getByLabel("What do you want to work on?").fill(ask);
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/workspace\/scarf/);
  await agree(page);
  await expect(page.getByTestId("scarf-card-lead")).toHaveText(/^By hand calculation it carries up to [\d,.]+\sN\/mm in tension, an upper estimate, before a 90° ply cracks between its fibres/);
  expect(sent.plans).toEqual([{ ask, scarf: {} }]);
  await expect(cards(page)).toContainText("Treat the load as an upper estimate, and do not use it as the load the repair may carry.");
  await expect(cards(page)).toContainText("No factor of safety is counted here. If your message has one, state it again");
  await expect(cards(page)).toContainText("The load worked was above the tested load every time, by enough to matter.");
  await expect(cards(page)).toContainText("What gives out first is not proven either");
  await expect(cards(page)).toContainText("counts only where this answer names it, so check the values it used");
  await expect(cards(page)).toContainText("Check each value under Values: one read for the wrong part");
  await expect(cards(page)).toContainText("plies coming apart");
  // which side and which way each value was used for, never folded (ADR-0243 amendment 7)
  await expect(page.getByTestId("scarf-card-solved")).toHaveText(/^Worked with: the laminate \(skin\), 2\.08\smm thick, its plies' own strengths; the patch, 2\.08\smm thick, its plies' own strengths; the adhesive, 0\.2\smm thick, 34\sMPa in shear\.$/);
  await expect(page.getByTestId("scarf-card-values")).toContainText("The laminate (skin): strength along the fibres, compression");
  await expect(page.getByTestId("scarf-card-values")).toContainText("The patchwhat was removed, put back");
  await expect(page.getByTestId("scarf-drawing")).toBeVisible();
  await expect(page.getByTestId("scarf-first")).toHaveCount(1);
  await expect(page.getByTestId("scarf-loads").locator("g[data-strong=true]")).toHaveCount(2);
  for (const fold of ["scarf-lengths", "scarf-values", "scarf-assumptions"]) { await page.getByTestId(fold).locator("summary").click(); await expect(page.getByTestId(fold).locator("> div")).toBeVisible(); }
  await expect(page.getByTestId("workspace-title")).toHaveText("Scarf repair, 25 to 1");
  expect(bannedIn(await page.getByTestId("scarf-assistant").innerText())).toEqual([]);
  expect(errors).toEqual([]);
});

test("the next question is answered from the same answer, and one of why from our pages, the scarf's own first", async ({ page }) => {
  const sent = await play(page, ["plates"]);
  await open(page);
  await say(page, fixture("plates").proposed.ask); await agree(page);
  await expect(page.getByTestId("scarf-card-lead")).toHaveText(/^The bond's shear stress peaks at 4\.5\sksi/);
  await expect(page.getByTestId("scarf-bond")).toBeVisible();
  await page.getByTestId("scarf-next").getByRole("button", { name: "What load does it carry?" }).click();
  await expect(cards(page)).toHaveCount(2);
  await expect(cards(page).last().getByTestId("scarf-card-lead")).toHaveText(/before the laminate \(aluminium\) reaches its strength$/);
  await say(page, "Why does a longer scarf carry more?");
  await expect(page.getByText("A shallower slope spreads the load over more bond.")).toBeVisible();
  expect(sent.questions[0].about).toBe("scarf");
  expect(sent.plans).toHaveLength(1);
});

test("a value left out is asked for, the length a load needs is found, and slopes are compared", async ({ page }) => {
  const sent = await play(page, ["missing", "length", "compare"]), { ask } = fixture("missing").proposed;
  await open(page);
  await say(page, ask);
  await expect(page.getByTestId("scarf-asks").getByTestId("plan-question")).toContainText("the adhesive's thickness");
  await expect(cards(page)).toHaveCount(0);
  await say(page, "0.2 mm, and it must carry 380 N/mm"); await agree(page);
  await expect(page.getByTestId("scarf-card-lead")).toHaveText(/needs a scarf at least 11\.18\smm long, 5\.37 to 1$/);
  await expect(cards(page)).toContainText("Treat this length as the least it needs, and do not build to it.");
  expect(sent.plans[1].ask).toContain(ask);
  expect(sent.plans[1].scarf).toEqual({});
  await say(page, fixture("compare").proposed.ask); await agree(page);
  await expect(page.getByTestId("scarf-compare")).toContainText("40 to 1 carries the most");
  await expect(cards(page).first()).toHaveAttribute("data-state", "old");
});

test("a fracture energy is no load: the answer keeps the repair's load and names it, a message that is only one changes nothing, and a figure that may be either is asked of", async ({ page }) => {
  const sent = await play(page, ["factor-held", "energy", "energy-only", "energy-or-load", "energy"]);
  await open(page);
  await say(page, fixture("factor-held").proposed.ask); await agree(page);
  await say(page, fixture("energy").proposed.ask);
  await expect(cards(page)).toHaveCount(2);
  await expect(cards(page).last()).toContainText('Not used: "GIc = 0.3 N/mm". This calculation takes no fracture energy or toughness.');
  await expect(cards(page).last()).toContainText("600");
  await expect(cards(page).last().getByTestId("scarf-card-lead")).not.toHaveText(/^Yes|What is checked/);
  await say(page, fixture("energy-only").proposed.ask);
  await expect(page.getByText("Nothing changed", { exact: true })).toBeVisible();
  await expect(page.getByText(/changes nothing\. The load is still 600\sN\/mm\./)).toBeVisible();
  await expect(cards(page)).toHaveCount(2);
  await say(page, fixture("energy-or-load").proposed.ask);
  await expect(page.getByTestId("plan-question")).toHaveText(/^Is 0\.4\sN\/mm the load, or a fracture energy\?$/);
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/scarf-energy.png`, fullPage: true });
  await say(page, "a fracture energy");
  await expect.poll(() => sent.plans.at(-1)!.ask).toBe("0.4 N/mm opening. 0.4 N/mm is a fracture energy.");
});

test("the conversation is there again after a reload, and in the list of earlier ones", async ({ page }) => {
  const server = new Conversations();
  await play(page, ["slope"], true, server);
  await open(page);
  await say(page, fixture("slope").proposed.ask); await agree(page);
  await expect(cards(page)).toHaveCount(1);
  await expect.poll(() => [...server.rows.values()].map((r) => [r.kind, r.name])).toEqual([["scarf", "Scarf repair, 25 to 1"]]);
  await expect(page).toHaveURL(/\?c=/);
  await page.waitForTimeout(900);
  await page.reload();
  await ready(page);
  await expect(cards(page)).toHaveAttribute("data-state", "current");
  await page.goto("/workspace");
  await expect(page.locator(".wk-side, #workspace-side").first()).toContainText("Scarf repair, 25 to 1");
});

test("an example fills the message box and sends nothing; with no model reading here that is said", async ({ page }) => {
  const sent = await play(page, [], false);
  await open(page);
  await page.getByTestId("scarf-example").first().click();
  await expect(page.getByLabel("Message the scarf repair assistant")).toHaveValue(/flush scarf of 25 to 1/);
  expect(sent.plans).toEqual([]);
  await page.keyboard.press("Enter");
  await expect(page.getByText("Sentences can't be read here right now")).toBeVisible();
});

test("a factor of safety stated is counted in the answer, on the figures and in a comparison", async ({ page }) => {
  await play(page, ["factor-held", "factor-compare"]);
  await open(page);
  await say(page, fixture("factor-held").proposed.ask); await agree(page);
  await expect(page.getByTestId("scarf-card-lead")).toHaveText(/^It does not keep the factor of safety of 2 at your 600\sN\/mm: with it the most is 525\sN\/mm$/);
  await expect(cards(page)).toContainText(/One factor of safety is counted: 2 \(".*?"\), on the load\. The loads that parts give out at, and the bond's stress, are without it\. Check this against what you wrote/);
  await expect(cards(page)).not.toContainText("No factor of safety is counted here");
  await expect(page.getByTestId("scarf-loads")).toContainText("your load × 2, 1,200");
  await expect(cards(page)).toContainText("without the factor of safety");
  await say(page, "Compare slopes of 8, 10 and 12 to 1."); await agree(page);
  await expect(page.getByTestId("scarf-compare")).toContainText("12 to 1 carries the most in tension: 630");
  await expect(page.getByTestId("scarf-compare")).toContainText("The factor is not kept at your load with 8 to 1 and 10 to 1.");
});

test("a number the answer left out stays first on every later answer, over a factor stated next and a reload, until the engineer leaves it out", async ({ page }) => {
  const server = new Conversations(), leads = "Without part of what you wrote", quote = "The laminate's strength is factored by 0.8";
  const sent = await play(page, ["left-out", "left-out-factor"], true, server);
  await open(page);
  await say(page, fixture("left-out").proposed.ask); await agree(page);
  await expect(page.getByTestId("scarf-card-lead")).toHaveText(new RegExp(`^${leads}`));
  await expect(cards(page)).toContainText(quote);
  await expect(page.getByTestId("scarf-settle").getByText("Leave it out", { exact: true })).toBeVisible();
  await say(page, fixture("left-out-factor").proposed.ask);
  await expect(cards(page)).toHaveCount(2);
  const now = cards(page).last();
  await expect(now.getByTestId("scarf-card-lead")).toHaveText(new RegExp(`^${leads}.*1,000\\sN/mm`));
  await expect(now).toContainText(quote);
  await expect(now).toContainText("One factor of safety is counted: 1.5");
  await expect(now).toContainText(CHECKS);
  await expect.poll(() => [...server.rows.values()].some((r) => JSON.stringify(r).includes(quote))).toBe(true);
  await page.waitForTimeout(900); // the conversation is kept a moment after the answer
  await page.reload();
  await ready(page);
  await expect(now.getByTestId("scarf-card-lead")).toHaveText(new RegExp(`^${leads}`));
  await expect(now).toContainText(quote);
  await page.getByTestId("scarf-settle").getByText("Leave it out", { exact: true }).click();
  await expect(page.getByText(/^Left out, as you said:/)).toBeVisible();
  await expect(cards(page).last().getByTestId("scarf-card-lead")).not.toHaveText(new RegExp(leads));
  await expect(cards(page).last()).not.toContainText(NOT_ALL);
  await expect(page.getByTestId("scarf-settle").getByText("Leave it out", { exact: true })).toHaveCount(0);
  expect(sent.plans).toHaveLength(2);
});

test("a second factor of safety that no value has is named under every answer, over a reload, until both are given as one", async ({ page }) => {
  const server = new Conversations(), now = cards(page).last(), both = "Use a factor of safety of 2.25 for all of them";
  const sent = await play(page, ["over-first", "over-again", "over-both"], true, server);
  await open(page);
  await say(page, fixture("over-first").proposed.ask); await agree(page);
  await expect(now.getByTestId("scarf-card-lead")).toHaveText(/1,000\sN\/mm/);
  await expect(now).not.toContainText(NOT_ALL);
  await expect(page.getByTestId("scarf-over")).toHaveCount(0);
  await say(page, fixture("over-again").proposed.ask);
  await expect(cards(page)).toHaveCount(2);
  await expect(now.getByTestId("scarf-card-lead")).toHaveText(/1,000\sN\/mm/);
  await expect(now).toContainText(OUT);
  await expect(now).toContainText(CHECKS);
  await expect(page.getByTestId("scarf-over")).toHaveText([both]);
  await expect.poll(() => [...server.rows.values()].some((r) => JSON.stringify(r).includes("Use a second factor of safety of 1.5 for heat"))).toBe(true);
  await page.waitForTimeout(900); // the conversation is kept a moment after the answer
  await page.reload();
  await ready(page);
  await expect(now).toContainText(OUT);
  await expect(now).toContainText(CHECKS);
  await expect(page.getByTestId("scarf-over")).toHaveText([both]);
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}-out.png` });
  await page.getByTestId("scarf-over").first().click();
  await expect(now.getByTestId("scarf-card-lead")).toHaveText(/666\.7\sN\/mm/);
  await expect(now).toContainText("One factor of safety is counted: 2.25");
  await expect(now).not.toContainText(NOT_ALL);
  await expect(now).not.toContainText("Stated and not counted");
  await expect(page.getByTestId("scarf-over")).toHaveCount(0);
  await expect(page.getByTestId("scarf-settle").getByText("Leave it out", { exact: true })).toHaveCount(0);
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}-all.png` });
  expect(sent.plans.map((p) => p.ask)).toEqual([fixture("over-first").proposed.ask, fixture("over-again").proposed.ask, both]);
  expect(fixture("over-both").proposed.ask).toBe(both); // the answer played is the server's to the button's own words
});

for (const [says, press, words, stays] of [["it is in a strength already", "It is in a strength already", `Held as in a strength already, by your answer: ${SECOND}. When a strength is stated anew or compared, this is asked again.`, "It is not in a strength"], ["it is left out", "Leave it out", `Left out, as you said: the factor of safety ${SECOND}.`, null]] as const)
  test(`a second factor of safety is settled by its own button, with nothing planned: ${says}`, async ({ page }) => {
    const sent = await play(page, ["over-first", "over-again"]), rows = page.getByTestId("scarf-settle").getByRole("listitem");
    await open(page);
    await say(page, fixture("over-first").proposed.ask); await agree(page);
    await expect(cards(page)).toHaveCount(1);
    await expect(rows).toHaveCount(0);
    await say(page, fixture("over-again").proposed.ask);
    await expect(cards(page).last()).toContainText(OUT);
    await expect(rows).toHaveCount(1);
    await say(page, "leave it out"); // those words can be either answer: nothing goes, and the buttons stay
    await expect(page.getByText(/^Nothing was left out yet: a factor of safety can be in the load already, or not wanted/)).toBeVisible();
    await expect(rows).toHaveCount(1);
    if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}-settle.png` });
    await rows.getByText(press, { exact: true }).click();
    await expect(page.getByText(words)).toBeVisible();
    await expect(cards(page).last()).not.toContainText(NOT_ALL);
    await expect(cards(page).last().getByTestId("scarf-card-lead")).toHaveText(/1,000\sN\/mm/);
    await expect(page.getByTestId("scarf-over")).toHaveCount(0);
    if (stays) { await expect(cards(page).last()).toContainText("in a strength already, by your answer"); await rows.getByText(stays, { exact: true }).click(); await expect(cards(page).last()).toContainText(OUT); }
    else await expect(rows).toHaveCount(0);
    expect(sent.plans).toHaveLength(2);
  });

test("an answer that a strength has a factor in it already ends beside strengths compared, and Undo does not bring back one taken back", async ({ page }) => {
  const sent = await play(page, ["over-first", "over-again", "over-compare", "over-slope"]), rows = page.getByTestId("scarf-settle").getByRole("listitem"), now = cards(page).last();
  const inStrength = () => rows.getByText("It is in a strength already", { exact: true }).click(), row = page.getByTestId("scarf-compare").last(), lead = row.getByTestId("scarf-compare-lead");
  await open(page);
  for (const name of ["over-first", "over-again"]) { await say(page, fixture(name).proposed.ask); if (name === "over-first") await agree(page); await expect(rows).toHaveCount(name === "over-first" ? 0 : 1); }
  await inStrength();
  await expect(now).toContainText("in a strength already, by your answer");
  await say(page, fixture("over-compare").proposed.ask); await agree(page);
  await expect(lead).toHaveText(/^Without part of what you wrote, .*700\sMPa carries the most/);
  await expect(row).toContainText(OUT);
  await inStrength(); // under the comparison: it is said of the scarf's own strength, and of none compared
  await expect(rows.getByText("It is not in a strength", { exact: true })).toBeVisible();
  await expect(lead).toHaveText(/^Without part of what you wrote, .*700\sMPa carries the most/);
  await expect(row).toContainText(`In the scarf's own value and not in those compared, which are stated anew: ${SECOND}.`);
  await expect(row).not.toContainText("by your answer");
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}-compared.png` });
  await say(page, fixture("over-slope").proposed.ask);
  await expect(now).toContainText("in a strength already, by your answer");
  await expect(page.getByTestId("scarf-undo")).toBeVisible();
  await say(page, "That was wrong."); // lost on the way: it is on the record all the same
  await expect(page.getByText("Not worked", { exact: true })).toBeVisible();
  await expect(rows.getByText("It is in a strength already", { exact: true })).toBeVisible();
  await page.getByTestId("scarf-undo").click();
  await expect(page.getByText(/^Undone\. The scarf is as it was/)).toBeVisible();
  await expect(rows.getByText("It is in a strength already", { exact: true })).toBeVisible();
  await expect(rows.getByText("It is not in a strength", { exact: true })).toHaveCount(0);
  if (process.env.SHOT) await page.screenshot({ path: `${process.env.SHOT}-undone.png` });
  expect(sent.plans).toHaveLength(5);
});

test("a message lost on the way stays named under every later answer, over a reload, with no yes, until the engineer leaves it out", async ({ page }) => {
  const server = new Conversations(), lost = "Multiply the load by 3.", line = `Not worked: "${lost}". A factor of safety in it is not in this load`, now = cards(page).last();
  await play(page, ["over-first"], true, server);
  await open(page);
  let drop = true;
  await page.route(/\/v1\/workspace\/scarf-plans$/, (route) => { if (!drop) return route.fallback(); drop = false; return route.abort(); });
  await say(page, lost);
  await expect(page.getByRole("heading", { name: "Not worked" })).toBeVisible();
  await expect.poll(() => [...server.rows.values()].some((r) => JSON.stringify(r).includes(`"unworked":[{"n":1,"text":"${lost}"}]`))).toBe(true);
  await page.reload();
  await ready(page);
  await say(page, fixture("over-first").proposed.ask); await agree(page);
  await expect(now).toContainText(line);
  await expect(now).toContainText("One factor of safety is counted: 1.5");
  await expect(now.getByTestId("scarf-card-lead")).toHaveText(/^Without part of what you wrote/);
  await page.getByTestId("scarf-settle").getByText("Leave it out", { exact: true }).click();
  await expect(page.getByText(`Left out, as you said: the message "${lost}".`)).toBeVisible();
  await expect(cards(page).last()).not.toContainText(NOT_ALL);
});

test("a new statement's values are shown with their sides before any load, words that say one is wrong are planned with it, and the yes works the plan that was shown", async ({ page }) => {
  const server = new Conversations(), errors: string[] = [], check = page.getByTestId("scarf-confirm");
  page.on("pageerror", pageErrors(errors));
  const sent = await play(page, ["plates", "plates"], true, server), { ask } = fixture("plates").proposed;
  await open(page);
  await say(page, ask);
  await expect(check).toContainText("Are these the values you mean? Nothing is worked with them until you say yes.");
  await expect(check.getByRole("columnheader").nth(1)).toHaveText("The laminate (aluminium)");
  await expect(check.getByRole("columnheader").nth(2)).toHaveText("The patch (titanium)");
  await expect(check.getByTestId("scarf-confirm-called")).toHaveText("The laminate is “aluminium” and the patch is “titanium”. Check that these are not the other way round.");
  await expect(check.getByRole("row", { name: /^Modulus/ })).toHaveText(/^Modulus10\.3\sMsi16\sMsi$/);
  await expect(cards(page)).toHaveCount(0);
  await expect(page.getByTestId("scarf-assistant")).not.toContainText(/carries|peaks|fails? (?:at|first)|lb\/in in/);
  expect(bannedIn(await page.getByTestId("scarf-assistant").innerText())).toEqual([]);
  // a bare no asks which one, and sends nothing
  await say(page, "No");
  await expect(check).toHaveCount(2);
  await expect(check.last()).toContainText("say which one and what it should be");
  expect(sent.plans).toHaveLength(1);
  // what is wrong goes to the planner with the statement, and its values are shown again
  await say(page, "The patch is 0.2 in thick.");
  await expect(check).toHaveCount(3);
  expect(sent.plans[1]).toEqual({ ask: `${ask} The patch is 0.2 in thick.`, scarf: {} });
  expect(sent.approvals).toEqual([false, false]);
  // opened again, it still waits; a yes in words is the same yes
  await expect.poll(() => JSON.stringify([...server.rows.values()]).split('"role":"confirm"').length - 1).toBeGreaterThanOrEqual(3);
  await page.reload(); await ready(page);
  await expect(page.getByTestId("scarf-yes")).toHaveCount(1);
  await expect(cards(page)).toHaveCount(0);
  await say(page, "Yes, that's right");
  await expect(page.getByTestId("scarf-card-lead")).toHaveText(/^The bond's shear stress peaks at 4\.5\sksi/);
  await expect(page.getByTestId("scarf-yes")).toHaveCount(0);
  expect(sent.approvals).toEqual([false, false, true]);
  expect(sent.plans).toHaveLength(2);
  expect(errors).toEqual([]);
});

test("a yes that is lost on the way can be said again, and nothing is shown for it meanwhile", async ({ page }) => {
  await play(page, ["slope"]);
  let drop = true;
  await page.route(/\/scarf-plans\/[^/]+\/approve$/, (route) => { if (!drop || !(route.request().postDataJSON() as { confirmed?: boolean }).confirmed) return route.fallback(); drop = false; return route.abort(); });
  await open(page);
  await say(page, fixture("slope").proposed.ask);
  await page.getByTestId("scarf-yes").click();
  await expect(page.getByText("Not worked", { exact: true })).toBeVisible();
  await expect(cards(page)).toHaveCount(0);
  await agree(page);
  await expect(cards(page)).toHaveCount(1);
});
