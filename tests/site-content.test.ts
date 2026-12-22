import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import * as content from "../lib/site-content";
import { approach, company, footer, hero, industries, repair, sections, services, servicesIntro, teamIntro } from "../lib/site-content";
import { SEEN_KEY } from "../lib/site-opening";
import { team } from "../lib/team";

// The public site's words (ADR-0228): lib/site-content.ts holds every one, so a change of wording, a new service or a new
// industry is an edit to that file. These tests hold the file to what the page relies on (eight sections, a photograph for
// every service, repair step and industry) and to the voice's rules (docs/brain/voice.md).

const home = readFileSync("components/site/home.tsx", "utf8");
const drawn = `${home}\n${readFileSync("components/site/stage.tsx", "utf8")}`;
const media = readFileSync("lib/site-media.ts", "utf8");
/** The names a table of pictures in lib/site-media.ts has an entry for. */
function picturesIn(table: string): string[] {
  const body = new RegExp(`export const ${table}\\b[^=]*= \\{([\\s\\S]*?)\\n\\};`).exec(media)?.[1] ?? "";
  return [...body.matchAll(/^\s*(?:"([\w-]+)"|(\w+)):/gm)].map((match) => match[1] ?? match[2]);
}

test("the page has eight sections, in the order a visitor reads them, and draws every one", () => {
  assert.deepEqual(sections.map((section) => section.id), ["top", "repair", "problem", "services", "industries", "approach", "team", "contact"]);
  for (const section of sections) {
    assert.ok(section.label.trim().length > 0, section.id);
    assert.match(drawn, new RegExp(`id="${section.id}"`), `the page draws no section with the id ${section.id}`);
  }
});

test("every link the words carry leads to a section of the page, and the team's way in to the sign-in page", () => {
  const ids = sections.map((section) => `#${section.id}`);
  assert.ok(ids.includes(hero.primary.href), `${hero.primary.label}: ${hero.primary.href}`);
  assert.ok(hero.primary.label.trim().length > 0);
  // The hero has the one button. What stood beside it is a sign in the window's corner that the page goes on, which is
  // not a link and takes no press (the lead's review of 2026-12-14, ADR-0228 amendment 4).
  assert.equal("secondary" in hero, false);
  assert.ok(hero.scroll.trim().length > 0);
  assert.match(home, /<p className="an-scroll" aria-hidden="true">/);
  assert.doesNotMatch(home, /<a[^>]*an-scroll|hero\.secondary/);
  assert.deepEqual(footer.teamLogin, { label: "Team login", href: "/login" });
  assert.ok(existsSync(join("app", "login", "page.tsx")), "app/login/page.tsx");
  // the menu's sheet has room for five places
  assert.ok(sections.filter((section) => section.nav).length <= 5);
});

test("the team's way in is in the footer and nowhere in the header, whose one button leads to the contact section", () => {
  // The lead's review of 2026-12-13 (ADR-0228 amendment 1): "Team login" is not the header's button; it sits low on the page.
  const shell = readFileSync("components/site-shell.tsx", "utf8");
  const at = shell.indexOf("export function SiteFooter");
  assert.ok(at > 0, "components/site-shell.tsx has a footer");
  const [above, foot] = [shell.slice(0, at).replace(/\/\*[\s\S]*?\*\/|\/\/.*$/gm, ""), shell.slice(at)];
  assert.doesNotMatch(above, /teamLogin|Team login|\/login/, "the header names the team's way in");
  assert.equal((foot.match(/footer\.teamLogin\.href/g) ?? []).length, 1, "the footer links to the sign-in once");
  assert.match(above, /label: hero\.primary\.label, href: CONTACT_HREF/, "the header's button is the hero's first link, to the contact section");
  assert.equal(hero.primary.href, "#contact");
  // The button's words are the lead's (2026-12-14, ADR-0228 amendment 2; again on 2026-12-22: "instead of join waitlist,
  // will be Let's Work"): in the header, the menu and the page's last section.
  assert.equal(hero.primary.label, "Let's work");
  // each of them opens the form's sheet over the page (ADR-0228 amendment 9), and is a plain link where the sheet is not
  assert.equal((above.match(/className="an-(cta|button)" work>/g) ?? []).length, 2, "the header's button and the menu's");
  assert.match(above, /const mark = work \? \{ "data-an-work": "" \} : \{\};/);
  assert.match(home, /<a className="an-button" href=\{`mailto:\$\{CONTACT\.email\}`\} data-an-work="">/);
  const sheet = readFileSync("components/site/work-dialog.tsx", "utf8");
  assert.match(sheet, /export const WORK_LINK = "\[data-an-work\]";/);
  assert.match(sheet, /<SiteContactForm to=\{CONTACT\.email\} \/>/);
  assert.match(home, /<WorkDialog \/>/);
});

test("every service has a name, what the client gets back and a photograph the page has; every repair step and industry too", () => {
  const known = picturesIn("servicePictures");
  assert.ok(known.length >= 3, `the services' photographs by name: ${known.join(", ")}`);
  assert.ok(services.length >= 1);
  assert.equal(new Set(services.map((service) => service.id)).size, services.length, "the services' ids are unique");
  for (const service of services) {
    for (const words of [service.tag, service.name, service.text, service.caption]) assert.ok(words.trim().length > 0, service.id);
    assert.ok(service.deliverables.length >= 1 && service.deliverables.every((item) => item.trim().length > 0), `${service.id}: what the client gets back`);
    assert.ok(known.includes(service.picture), `${service.id}: lib/site-media.ts has no photograph named "${service.picture}"`);
    assert.match(service.id, /^[a-z][a-z-]*$/, `${service.id}: an id the page can use as an address`);
    // a service's id is a place on the page too, and must not take a section's
    assert.ok(!sections.some((section) => section.id === service.id), `${service.id} is a section's id`);
  }
  const steps = picturesIn("repairPictures");
  for (const step of repair.steps) assert.ok(steps.includes(step.picture), `${step.name}: lib/site-media.ts has no photograph named "${step.picture}"`);
  // the repair ends on the picture the analysis is drawn over, and says in words that the colours are a calculation
  assert.equal(repair.steps.at(-1)?.picture, "analysis");
  assert.ok(repair.analysisNote.trim().length > 0);
  const plates = picturesIn("renders");
  assert.ok(industries.length >= 1);
  assert.equal(new Set(industries.map((industry) => industry.id)).size, industries.length, "the industries' ids are unique");
  for (const industry of industries) {
    for (const words of [industry.name, industry.text]) assert.ok(words.trim().length > 0, industry.id);
    assert.ok(industry.parts.length >= 1, `${industry.id}: its parts`);
    assert.ok(plates.includes(industry.figure), `${industry.id}: lib/site-media.ts has no render named "${industry.figure}"`);
  }
  assert.match(readFileSync("components/site/industries.tsx", "utf8"), /renders\[industry\.figure\]/);
  // every picture a table names is a file the build has (a missing import fails the build, a missing file fails here first)
  for (const [, file] of media.matchAll(/from "@\/(public\/assets\/[^"]+)"/g)) assert.ok(existsSync(file), file);
  for (const [, file] of media.matchAll(/new URL\("\.\.\/(public\/assets\/[^"]+)"/g)) assert.ok(existsSync(file), file);
});

test("the lists the page plays have the length it draws: three lines of title in the hero, five steps of the repair, four of the approach", () => {
  assert.equal(hero.title.length, 3);
  for (const words of [...hero.title, hero.object]) assert.ok(words.trim().length > 0);
  assert.equal(repair.steps.length, 5);
  assert.equal(approach.steps.length, 4);
  for (const step of [...repair.steps, ...approach.steps]) assert.ok(step.name.trim().length > 0 && step.text.trim().length > 0, step.name);
});

/** Every word of the file a visitor can read: each string under its exports, without the addresses and the keys of the code. */
function wordsOf(value: unknown, key = ""): string[] {
  if (typeof value === "string") return ["id", "href", "figure", "picture"].includes(key) && !/\s/.test(value) ? [] : [value];
  if (Array.isArray(value)) return value.flatMap((item) => wordsOf(item, key));
  if (value !== null && typeof value === "object") return Object.entries(value).flatMap(([name, item]) => wordsOf(item, name));
  return [];
}
const words = wordsOf(content);

test("the words follow the voice: no exclamation mark, no hype, no emoji, and nothing that offers a sign-up, a trial or a list", () => {
  assert.ok(words.length >= 60, `${words.length} strings read`);
  for (const text of words) {
    assert.doesNotMatch(text, /!/, `an exclamation mark: "${text}"`);
    assert.doesNotMatch(text, /\b(revolutionary|world[- ]class|cutting[- ]edge|game[- ]chang\w+|best[- ]in[- ]class|unparalleled|next[- ]gen\w*|seamless\w*|leverag\w+|synerg\w+)\b/i, `hype: "${text}"`);
    assert.doesNotMatch(text, /\p{Extended_Pictographic}|#\w/u, `an emoji or a hashtag: "${text}"`);
    // the company sells engineering, not software (ADR-0228): nothing to sign up for, try or wait for
    assert.doesNotMatch(text, /\bearly access\b|\bsign up\b|\bwaitlist\b|\bjoin the list\b|\bfree trial\b|\bdemo\b|\bsubscribe\b/i, `"${text}"`);
    assert.equal(text, text.trim(), `"${text}" has a space at an end`);
    assert.doesNotMatch(text, / {2,}/, `"${text}" has a double space`);
  }
});

test("the words carry no number but the year of the cohort (voice: no number that nothing backs)", () => {
  // A number in marketing copy needs a record behind it (ADR-0028). The year of the cohort the team is part of is not a claim.
  const allowed = [/\b(Fall|Spring|Summer|Winter) 20\d\d\b/g];
  for (const text of words) {
    const rest = allowed.reduce((left, pattern) => left.replace(pattern, ""), text);
    assert.doesNotMatch(rest, /\d/, `a number: "${text}"`);
    assert.doesNotMatch(rest, /%|\bx faster\b|\btimes (faster|stronger|lighter|cheaper)\b/i, `a measured claim: "${text}"`);
  }
});

test("a count the words give is the count of the list beside it", () => {
  const said = (text: string): number | null => {
    const word = /\b(one|two|three|four|five|six|seven|eight|nine|ten)\b/i.exec(text)?.[1].toLowerCase();
    return word ? ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"].indexOf(word) : null;
  };
  // "Three kinds of work today." beside the services; "Five engineers…" over the team
  const kinds = said(servicesIntro.lede.split(".")[0]);
  if (kinds !== null) assert.equal(kinds, services.length, `"${servicesIntro.lede}" beside ${services.length} services: change the sentence with the list`);
  const engineers = said(teamIntro.title);
  if (engineers !== null) assert.equal(engineers, team.length, `"${teamIntro.title}" over ${team.length} people`);
});

test("the company is named once, and every portrait on the team has its picture in the build", () => {
  assert.equal(company.name, "Anisotropy");
  // the lead, 2026-12-14, of the small line over the headline (the mark, "Composites engineering · San Diego, CA"): "dont
  // need this". The hero starts at its headline; what the company does and where it is stay in the footer.
  assert.equal("eyebrow" in hero, false);
  assert.doesNotMatch(home, /an-hero-label|company\.location|company\.descriptor/);
  // and of the four words along the hero's foot ("01 Inspect, 02 Analyze, 03 Repair, 04 Prove"): "dont need this too"
  assert.equal("beats" in hero, false);
  assert.doesNotMatch(home, /an-beats/);
  // lib/site-media.ts imports each portrait so the build serves it from the folder the sign-in lets through; a person
  // whose photo is not listed there would be drawn without one
  for (const person of team) if (person.photo) assert.ok(media.includes(`"${person.photo}":`), `${person.name}: ${person.photo} is not in lib/site-media.ts`);
});

test("the layout's script, written on the server, gets the opening's key as a string: from a module that is not a client one", () => {
  // A value a server file imports from a "use client" file arrives as a reference, and the script written from it asked
  // the browser for a key named "undefined": the opening then played on every load instead of once in a tab.
  const layout = readFileSync("app/layout.tsx", "utf8");
  const from = /import \{[^}]*\bSEEN_KEY\b[^}]*\} from "@\/([^"]+)"/.exec(layout)?.[1];
  assert.ok(from, "app/layout.tsx imports SEEN_KEY");
  const source = readFileSync(`${from}.ts`, "utf8");
  assert.doesNotMatch(source, /^\s*["']use client["']/, `${from} is a client module`);
  assert.equal(SEEN_KEY, "an-opening-seen");
  // the opening remembers the tab under the same key: its own copy of the string, or this module's
  const opening = readFileSync("components/site/loader.tsx", "utf8");
  const own = /SEEN_KEY = "([^"]+)"/.exec(opening)?.[1];
  assert.ok(own === SEEN_KEY || (own === undefined && /import \{[^}]*\bSEEN_KEY\b[^}]*\} from "@\/lib\/site-opening"/.test(opening)), `the opening's key is ${own}`);
});
