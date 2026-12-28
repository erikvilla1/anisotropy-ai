/** One long conversation on the site, for finding where a design change does not reach every view. Not for main.
 *   npx tsx scripts/batch/journey.ts <steps.json> <out> <on|off> [site]
 * A step: {say}, {press: "#testid" | "words"}, {views: "name"}, {reload: true}, {goto: "/path"}, {settle: true}. */
import { chromium, type Page, type Request } from "@playwright/test";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { BOX } from "../site-check/chat";
import { tokenHeaders } from "../site-check/session";
import { BATCH_HEADER, carried, carries, type Site } from "./visit";

type Step = { say?: string; press?: string; views?: string; reload?: boolean; goto?: string; go?: boolean; optional?: boolean; file?: string; need?: string; report?: string; files?: string };
const [file, out, ai, where] = process.argv.slice(2);
const steps = JSON.parse(readFileSync(file, "utf-8")) as Step[];
mkdirSync(out, { recursive: true });
const token = tokenHeaders(process.env.CF_ACCESS_CLIENT_ID, process.env.CF_ACCESS_CLIENT_SECRET), signIn = process.env.BATCH_SIGN_IN?.trim();
const site: Site = { origin: where ?? "https://anisotropy.dev", token, headers: signIn ? { "cf-access-jwt-assertion": signIn } : {}, ai: ai === "on", minutes: 40, pictures: out };
const person = `b${Math.floor(Date.now() / 1000).toString(36)}-01`, began = Date.now(), at = () => Math.round((Date.now() - began) / 100) / 10;
const deadline = began + 40 * 60_000;
const START = "[data-testid=workspace-start] textarea";
const GO_ON = ["reading-confirm", "plan-approve", "plan-next-case", "cad-draft-example", "cad-chat-apply", "proposal-apply", "part-design-apply", "repair-apply", "cad-apply", "step-apply",
  "part-repair-open", "part-repair-replace-open", "workspace-part-start-draw", "workspace-draft-as-before", "switch-go", "verification-confirm", "cad-draft-fea"];
const log: Record<string, unknown>[] = [], calls: Record<string, unknown>[] = [];
const note = (e: Record<string, unknown>) => { log.push({ at: at(), ...e }); };
const save = () => { writeFileSync(join(out, "log.json"), JSON.stringify(log, null, 1)); writeFileSync(join(out, "calls.json"), JSON.stringify(calls)); };

const textOf = (page: Page, selector: string) => page.evaluate((s) => [...document.querySelectorAll<HTMLElement>(s)].filter((e) => e.offsetParent !== null).map((e) => e.innerText.trim()).join("\n---\n"), selector).catch(() => "");
const chatOf = (page: Page) => page.evaluate((selector) => {
  const box = [...document.querySelectorAll<HTMLTextAreaElement>(selector)].find((el) => el.offsetParent !== null);
  const root = box?.closest("[data-testid$='chat']") ?? box?.closest("section") ?? document.body;
  return [...root.querySelectorAll<HTMLElement>(".chat-user, .chat-assistant")].map((e) => (e.classList.contains("chat-user") ? "YOU: " : "AI: ") + e.innerText.trim());
}, BOX).catch(() => [] as string[]);

async function main() {
  const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || undefined, args: ["--disable-dev-shm-usage", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
  const context = await browser.newContext({ baseURL: site.origin, viewport: { width: 1440, height: 900 }, acceptDownloads: true });
  const page = await context.newPage();
  page.setDefaultTimeout(60_000);
  await page.route((url) => url.origin === site.origin && carries(site, url.pathname), async (route) => {
    try {
      const { headers, apart } = carried(site, person, new URL(route.request().url()).pathname, route.request().headers());
      if (!apart) return await route.continue({ headers });
      const answer = await route.fetch({ headers, maxRedirects: 0 }), link = answer.headers()["location"];
      if (answer.status() !== 307 || !link) return await route.fulfill({ response: answer });
      return await route.fulfill({ response: await context.request.get(link, { headers: { Origin: site.origin } }) });
    } catch { await route.abort().catch(() => undefined); }
  });
  const sent = new Map<Request, number>(), jobs = new Map<string, { state: string; heard: number }>();
  const ours = (r: Request) => { const u = new URL(r.url()); return u.origin === site.origin && u.pathname.startsWith("/api/") ? u : null; };
  page.on("request", (r) => { if (ours(r)) sent.set(r, Date.now()); });
  page.on("requestfailed", (r) => sent.delete(r));
  page.on("pageerror", (e) => note({ pageError: e.message.slice(0, 300) }));
  page.on("response", async (response) => {
    const r = response.request(), u = ours(r), from = sent.get(r) ?? Date.now();
    if (!u) return;
    const ms = Date.now() - from, json = (response.headers()["content-type"] ?? "").includes("json");
    const answer = json ? await response.text().catch(() => null) : null;
    sent.delete(r);
    calls.push({ at: Math.round((from - began) / 100) / 10, ms, method: r.method(), path: u.pathname.slice(4) + u.search, status: response.status(), body: r.postData()?.slice(0, 60_000) ?? null, answer: answer?.slice(0, 150_000) ?? null });
    try { const j = JSON.parse(answer ?? "null") as { job_id?: string; state?: string }; if (j?.job_id && j.state) jobs.set(j.job_id, { state: j.state, heard: Date.now() }); } catch { /* words */ }
  });
  const busy = async () => [...sent.keys()].some((r) => r.method() === "POST") || [...jobs.values()].some((j) => ["queued", "running"].includes(j.state) && Date.now() - j.heard < 45_000)
    || await page.evaluate(() => !!document.querySelector(".chat-typing, [data-testid=workspace-drafting], .plan-spin, [data-testid=plan-card][data-state=approving]")).catch(() => true);
  /** Waits until nothing is at work and the page has looked the same for 2.5 s; answers with the time it went still. */
  const settle = async (): Promise<number> => {
    let last = "", since = Date.now();
    while (Date.now() < deadline) {
      await page.waitForTimeout(300);
      const now = `${page.url()}${(await chatOf(page)).join("|")}${await textOf(page, "[data-testid=ws-card], [data-testid=workspace-start]")}`;
      if (now !== last || await busy()) { last = now; since = Date.now(); continue; }
      if (Date.now() - since > 2500) return Math.round((since - began) / 100) / 10;
    }
    throw new Error("out of time");
  };
  let n = 0;
  const shot = async (name: string) => { const f = `${String(++n).padStart(2, "0")}-${name}.jpg`; await page.screenshot({ path: join(out, f), type: "jpeg", quality: 62, timeout: 40_000 }).catch(() => undefined); return f; };
  const see = async (name: string, also: Record<string, unknown> = {}) => note({ name, url: page.url().replace(site.origin, ""), ...also, status: await textOf(page, "[data-testid=project-status]"), badge: await textOf(page, "[data-testid=cv-badge]"),
    chat: (await chatOf(page)).slice(-4), card: await textOf(page, "[data-testid=ws-card]"), tree: await textOf(page, "[data-testid=ws-rail]"), stage: await textOf(page, "[data-testid=ws-stage]"), start: await textOf(page, "[data-testid=workspace-start]"), picture: await shot(name) });
  const offered = async (allow: Set<string>) => {
    for (const id of GO_ON) {
      const b = page.locator(`[data-testid=${id}]:not([disabled])`).filter({ visible: true }).last();
      if (allow.has(id) || !(await b.count().catch(() => 0))) continue;
      const words = (await b.innerText().catch(() => "")).trim();
      await b.click({ timeout: 10_000 }).catch(() => undefined);
      return `${id} (${words})`;
    }
    return null;
  };
  await page.goto("/workspace?testing=on", { waitUntil: "domcontentloaded" });
  await page.locator(`${START}, ${BOX}`).filter({ visible: true }).first().waitFor();
  await settle();
  for (const [i, step] of steps.entries()) {
    const from = at();
    try {
      if (step.say) { // each sentence is paid with the testing key or not sent at all
        const testing = await page.evaluate(() => document.documentElement.dataset.testing ?? "off");
        note({ testing, before: i });
        if (testing !== "on") { console.log("stopped: the tab does not ask with the testing key"); save(); break; }
      }
      if (step.need) { // nothing more is asked of the model where the panel, its damage and its patch were never worked
        const there = (await page.locator("[data-testid=part-tools] button").filter({ visible: true }).allInnerTexts()).some((t) => t.trim() === step.need);
        note({ need: step.need, there, picture: await shot("need") });
        if (!there) { console.log(`stopped: ${step.need} is not on the page`); save(); break; }
      } else if (step.goto) { await page.goto(step.goto, { waitUntil: "domcontentloaded" }); await settle(); await see(`goto-${i}`, { step }); }
      else if (step.reload) { await page.reload({ waitUntil: "domcontentloaded" }); await settle(); await see(`reload-${i}`, { step }); }
      else if (step.file) {
        await page.goto("/workspace/part", { waitUntil: "domcontentloaded" }); await settle();
        await page.getByTestId("part-file-input").setInputFiles(join("scripts/batch", step.file)); await page.waitForTimeout(1500); const still = await settle();
        await see(`file-${i}`, { step, seconds: Math.round((still - from) * 10) / 10 });
        if (!(await page.locator(BOX).filter({ visible: true }).count())) throw new Error("the part did not open");
      } else if (step.press) {
        const l = step.press.startsWith("#") ? page.getByTestId(step.press.slice(1)) : page.getByRole("button", { name: step.press, exact: true }).or(page.getByRole("link", { name: step.press, exact: true })).or(page.getByText(step.press, { exact: true }));
        await l.filter({ visible: true }).last().click({ timeout: 8000 }); await settle(); await see(`press-${i}`, { step });
      } else if (step.files) { // the files for an engineer's own programs, each pressed as a person would and kept (step 6)
        const shut = page.locator("[data-testid=details-toggle]:visible"); if (await shut.count() && (await shut.first().getAttribute("aria-expanded")) !== "true") await shut.first().click();
        const panel = page.locator("[data-testid=part-damage-files]").filter({ visible: true }).first(); await panel.waitFor({ timeout: 8000 });
        const saved: string[] = [];
        for (const key of await panel.locator("button").evaluateAll((all) => all.map((b) => (b as HTMLElement).dataset.testid ?? ""))) {
          const [file] = await Promise.all([page.waitForEvent("download", { timeout: 30000 }), panel.locator(`[data-testid=${key}]`).click()]);
          await file.saveAs(`${out}/${step.files}/${file.suggestedFilename()}`); saved.push(`${key} ${file.suggestedFilename()}`);
          await page.waitForTimeout(300);
        }
        await panel.scrollIntoViewIfNeeded();
        note({ files: step.files, saved, text: await panel.innerText(), picture: await shot(`${step.files}-files`) });
        await page.getByTestId("details-close").click({ timeout: 5000 }).catch(() => undefined);
      } else if (step.report) { // the part's report: every cell with its run, its text, a picture and the printed PDF (step 5)
        const shut = page.locator("[data-testid=details-toggle]:visible"); if (await shut.count() && (await shut.first().getAttribute("aria-expanded")) === "true") await shut.first().click();
        await page.locator("[data-testid=part-report-open]:visible").first().click({ timeout: 8000 });
        const paper = page.locator("[data-testid=part-report]"); await paper.waitFor({ timeout: 8000 });
        const cells = await paper.locator("td[data-run]").evaluateAll((all) => all.map((c) => [c.getAttribute("data-run"), c.closest("tr")?.getAttribute("data-row"), c.textContent]));
        const table = await paper.locator("[data-testid=part-damage-table] td").evaluateAll((all) => all.map((c) => [c.getAttribute("data-state"), c.closest("tr")?.getAttribute("data-row"), c.textContent]));
        note({ report: step.report, run: await paper.getAttribute("data-run"), cells, table, text: await paper.innerText(), picture: await shot(`${step.report}-report`) });
        await page.pdf({ path: `${out}/${step.report}.pdf`, format: "Letter", printBackground: true, margin: { top: "16mm", bottom: "16mm", left: "14mm", right: "14mm" } }).catch((e: Error) => note({ pdf: String(e).slice(0, 200) }));
        await page.locator("[data-testid=part-report-back]").click();
      } else if (step.views) {
        const testids = await page.evaluate(() => [...new Set([...document.querySelectorAll<HTMLElement>("[data-testid]")].filter((e) => e.offsetParent !== null).map((e) => e.dataset.testid))]);
        note({ views: step.views, testids });
        for (const state of await page.locator("[data-testid=part-tools] button").filter({ visible: true }).allInnerTexts().catch(() => [] as string[])) {
          if (!/undamaged|damaged|patch/i.test(state)) continue;
          await page.locator("[data-testid=part-tools] button").filter({ hasText: new RegExp(`^${state.replace(/[()]/g, ".")}$`) }).first().click({ timeout: 5000 }).catch(() => undefined);
          await page.waitForTimeout(1500);
          note({ views: step.views, state, stage: await textOf(page, "[data-testid=ws-stage]"), picture: await shot(`${step.views}-${state.toLowerCase().replace(/\W+/g, "-")}`) });
        }
        const open = page.locator("[data-testid=details-toggle], .cv-answer-actions button").filter({ visible: true }).first();
        if (await open.count()) { await open.click({ timeout: 5000 }).catch(() => undefined); await page.waitForTimeout(800); note({ views: step.views, details: await textOf(page, "[data-testid=ws-details]"), picture: await shot(`${step.views}-details`) });
          await page.getByTestId("details-close").click({ timeout: 5000 }).catch(() => undefined); }
      } else if (step.say) {
        const box = page.locator(`${START}, ${BOX}`).filter({ visible: true }).first();
        await box.waitFor(); await box.fill(step.say); await box.press("Enter");
        await page.waitForTimeout(700);
        const pressed: Record<string, unknown>[] = [], seen = new Set<string>();
        let still = await settle();
        for (let k = 0; k < 8 && step.go !== false; k++) {
          await see(`say-${i}-${k}`, { step, waiting: still - from });
          const press = await offered(seen);
          if (!press) break;
          const t = at();
          await page.waitForTimeout(500); still = await settle();
          pressed.push({ press, seconds: Math.round((still - t) * 10) / 10 });
        }
        await see(`said-${i}`, { step, from, seconds: Math.round((still - from) * 10) / 10, pressed });
      }
    } catch (error) {
      note({ step, failed: String(error).split("\n")[0].slice(0, 300), picture: await shot(`failed-${i}`) });
      if (step.file) { save(); break; }
      if (!step.optional) console.log(`step ${i + 1} failed`);
    }
    save();
    console.log(`step ${i + 1} of ${steps.length} at ${at()} s`);
  }
  await browser.close();
}
main().catch((error: unknown) => { note({ broke: String(error).slice(0, 400) }); save(); console.error(String(error).split("\n")[0]); process.exitCode = 1; });
