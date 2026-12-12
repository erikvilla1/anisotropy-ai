import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";
import { CouponVisual } from "../components/coupon-visual";
import { keepPlaying } from "../components/home/hero-video-keeper";
import { MediaSlot } from "../components/media-slot";
import { comingTests, listed, roadmap, validationGate } from "../lib/about-content";
import { bannedIn } from "../lib/studio-copy";

// The words a visitor reads. The public site is one page (ADR-0228): the home page, drawn by components/site from the words in
// lib/site-content.ts, under the header and footer of components/site-shell.tsx. Its words are held to what the audit of
// 2026-11-12 left the marketing pages with: no empty picture slot, no internal tool, record or old product name, and the ↗ arrow
// only on a link that opens a new tab.

const tsxIn = (dir: string): string[] => readdirSync(dir, { withFileTypes: true })
  .filter((entry) => entry.isFile() && entry.name.endsWith(".tsx"))
  .map((entry) => join(dir, entry.name).split("\\").join("/"));
/** The public site: its pages, its shell, every component of the page and its drawings, and the words themselves. */
const SITE_FILES = [
  "app/page.tsx",
  "app/early-access/page.tsx",
  "app/contact/page.tsx",
  "app/login/page.tsx",
  "components/site-shell.tsx",
  ...tsxIn("components/site"),
  ...tsxIn("components/site/figures"),
  "lib/site-content.ts",
  "lib/team.ts",
];
/** What the site had before, unmounted and kept (ADR-0228): the old pages' parts, the home page's product demo (ADR-0095) and
 * the calculator's tour. No page shows them, and their words are held to the same rules for as long as the files stay; one
 * that is deleted is no longer read. */
const KEPT_FILES = [
  "components/contact/contact-form.tsx",
  "components/services/service-page.tsx",
  "components/closing-band.tsx",
  "components/coupon-visual.tsx",
  "components/media-slot.tsx",
  "components/home/product-demo.tsx",
  "components/home/product-demo-copy.ts",
  "components/home/demo-tour.tsx",
  "components/home/laminate-hero.tsx",
  "components/home/laminate-panels.tsx",
  "components/home/scroll-to-explore.tsx",
  "components/home/hero-video-keeper.tsx",
  "lib/services.ts",
  "lib/about-content.ts",
].filter((file) => existsSync(file));
const MARKETING_FILES = [...SITE_FILES, ...KEPT_FILES];

/** Attributes whose values are addresses, classes or settings, not words a visitor reads. */
const CODE_ATTRIBUTES = new Set(["className", "href", "src", "id", "key", "type", "rel", "target", "role", "poster", "ratio", "kind", "mode", "sizes", "webpSrcSet", "media", "preload", "htmlFor", "inputMode", "autoComplete", "style"]);

function parse(file: string): ts.SourceFile {
  return ts.createSourceFile(file, readFileSync(file, "utf8"), ts.ScriptTarget.Latest, true, file.endsWith(".tsx") ? ts.ScriptKind.TSX : ts.ScriptKind.TS);
}

/** Every piece of text in a source file that can reach the page: string literals, template text and JSX text, without module
 * names, the values of code attributes, a data attribute's name set through an object, a type, a value compared with, or
 * comments. */
function wordsOf(file: string): string[] {
  const words: string[] = [];
  const visit = (node: ts.Node) => {
    if (ts.isImportDeclaration(node) || ts.isExportDeclaration(node)) return;
    if (ts.isJsxAttribute(node)) {
      const name = node.name.getText();
      if (CODE_ATTRIBUTES.has(name) || name.startsWith("data-")) return;
    }
    // `{ "data-run-id": … }` spread onto an element names an attribute, as `data-run-id=` does in JSX; its value is still read.
    if (ts.isStringLiteral(node) && ts.isPropertyAssignment(node.parent) && node.parent.name === node && node.text.startsWith("data-")) return;
    // A string in a type (`TourView["engine"]`) or compared with (`id === "engine"`) is a key in the code, not a word on the page.
    if (ts.isLiteralTypeNode(node)) return;
    if (ts.isStringLiteral(node) && ts.isBinaryExpression(node.parent)
      && [ts.SyntaxKind.EqualsEqualsEqualsToken, ts.SyntaxKind.ExclamationEqualsEqualsToken].includes(node.parent.operatorToken.kind)) return;
    if (ts.isCallExpression(node) && /(querySelector|getElementById|matchMedia|addEventListener|removeEventListener)$/.test(node.expression.getText())) return;
    if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) words.push(node.text);
    else if (ts.isTemplateExpression(node)) words.push(node.head.text, ...node.templateSpans.map((span) => span.literal.text));
    else if (ts.isJsxText(node) && node.text.trim()) words.push(node.text.trim());
    ts.forEachChild(node, visit);
  };
  visit(parse(file));
  return words;
}

test("an empty media slot renders nothing, a picture keeps its space, and a clip can be paused and never plays for reduced motion", () => {
  assert.equal(renderToStaticMarkup(createElement(MediaSlot, { label: "A coupon in the tensile frame" })), "");
  assert.equal(renderToStaticMarkup(createElement(MediaSlot, { label: "A coupon", kind: "clip" })), "");
  const picture = renderToStaticMarkup(createElement(MediaSlot, {
    label: "Microscopy", src: "/assets/images/microscopy.jpg", alt: "Microscopy image", width: 2880, height: 2160,
    webpSrcSet: "/assets/images/microscopy-800.webp 800w", sizes: "50vw",
  }));
  assert.match(picture, /<picture><source type="image\/webp" srcSet="\/assets\/images\/microscopy-800.webp 800w" sizes="50vw"\/><img src="\/assets\/images\/microscopy.jpg" width="2880" height="2160"/);
  assert.doesNotMatch(picture, /SLOT/);
  const clip = renderToStaticMarkup(createElement(MediaSlot, { label: "A layup", kind: "clip", src: "/assets/clips/layup.mp4" }));
  assert.match(clip, /<video[^>]* controls=""/);
  assert.match(clip, /<source src="\/assets\/clips\/layup.mp4" media="\(prefers-reduced-motion: no-preference\)"\/>/);
});

test("the public site names no internal tool, record or old product name, and Abaqus only as the input file they export", () => {
  // the page's own parts are all read: its sections, its hero, its form and its drawings
  for (const part of ["home", "hero", "industries", "repair-sequence", "contact-form", "layup-rail", "opening"])
    assert.ok(SITE_FILES.includes(`components/site/${part}.tsx`), `components/site/${part}.tsx`);
  assert.ok(SITE_FILES.filter((file) => file.startsWith("components/site/figures/")).length >= 3, "the drawings");
  for (const file of MARKETING_FILES) {
    for (const text of wordsOf(file)) {
      // Erik's decision D18 of 2026-11-12: the site says "Abaqus input file (.inp)" and never names the reference solver.
      const shown = text.replace(/Abaqus input file \(\.inp\)/g, "");
      assert.deepEqual(bannedIn(shown), [], `${file}: "${text}"`);
      assert.doesNotMatch(text, /\bthe studio\b|\bstudio (session|job)s?\b|\bthe chat\b|\bengine says\b|\bthe engine'?s?\b|\bour (kernel|engine)\b/i, `${file}: "${text}"`);
      assert.doesNotMatch(text, /IMAGE SLOT|CLIP SLOT|github\.com|\/v1\/|ncamp-|\bdecks?\b/i, `${file}: "${text}"`);
      // Erik's decision D4 of 2026-11-12: a customer gets the report and the Abaqus input file; the full package stays in the
      // developer view, so no page offers it, the reference solver's input or a run record.
      assert.doesNotMatch(text, /\bfull package\b|\breference solver inputs?\b|\bsolver inputs\b|\brun record\b/i, `${file}: "${text}"`);
    }
  }
});

test("the north-east arrow is kept for links that open a new tab; links on the site point right", () => {
  for (const file of MARKETING_FILES.filter((name) => name.endsWith(".tsx"))) {
    const source = parse(file);
    const visit = (node: ts.Node) => {
      if ((ts.isJsxSelfClosingElement(node) || ts.isJsxOpeningElement(node)) && /^(ArrowUpRight|MoveUpRight)$/.test(node.tagName.getText())) {
        let parent: ts.Node | undefined = node.parent;
        while (parent && !(ts.isJsxElement(parent) && /^(a|Link)$/.test(parent.openingElement.tagName.getText()))) parent = parent.parent;
        const opens = parent && ts.isJsxElement(parent)
          ? parent.openingElement.attributes.properties.some((attribute) => ts.isJsxAttribute(attribute) && attribute.name.getText() === "target" && attribute.initializer?.getText() === '"_blank"')
          : false;
        assert.ok(opens, `${file}: ${node.tagName.getText()} outside a link that opens a new tab, at ${source.getLineAndCharacterOfPosition(node.getStart()).line + 1}`);
      }
      ts.forEachChild(node, visit);
    };
    visit(source);
  }
});

test("The Basement's mark is shown once, in the team section of the home page (ADR-0081 amendments 2 and 3, ADR-0228)", () => {
  const sources = (dir: string): string[] => readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) return sources(path);
    return /\.(tsx?|css)$/.test(entry.name) ? [path] : [];
  });
  // Two files name the mark's file: the list of the site's pictures, which the home page draws from, and the team band of
  // the About page, kept and unmounted. The copy recoloured in white stays out of the repository.
  const naming = ["app", "components", "lib"].flatMap(sources).filter((file) => /uc-san-diego-the-basement/.test(readFileSync(file, "utf8")));
  assert.deepEqual(naming.sort(), [join("components", "team-band.tsx"), join("lib", "site-media.ts")].sort());
  assert.equal((readFileSync("lib/site-media.ts", "utf8").match(/uc-san-diego-the-basement/g) ?? []).length, 1);
  // The page draws it once, with the words beside it, and no page mounts the old band.
  const home = readFileSync("components/site/home.tsx", "utf8");
  assert.equal((home.match(/<img src=\{basementMark\.src\}/g) ?? []).length, 1);
  assert.match(home, /alt="UC San Diego, The Basement"/);
  for (const file of sources("app").filter((name) => name.endsWith(".tsx"))) assert.doesNotMatch(readFileSync(file, "utf8"), /TeamBand|team-band/, file);
  for (const file of sources(join("components", "site"))) assert.doesNotMatch(readFileSync(file, "utf8"), /TeamBand|team-band/, file);
  assert.equal(existsSync(join("public", "assets", "partners", "uc-san-diego-the-basement.png")), true);
  assert.equal(existsSync(join("public", "assets", "partners", "uc-san-diego-the-basement-white.png")), false);
});

test("the coupon illustration carries no words of its own, which would shrink with it", () => {
  for (const mode of ["geometry", "stress", "failure"] as const) {
    const svg = renderToStaticMarkup(createElement(CouponVisual, { mode }));
    assert.doesNotMatch(svg, /<text/, mode);
    assert.match(svg, /aria-label="Illustration of the ASTM D3039 tension strip with bonded tabs/);
  }
});

test("the roadmap kept from the About page lists the tests to come once, and says what is next as a milestone", () => {
  assert.equal(listed(["a", "b", "c"]), "a, b, and c");
  assert.equal(listed(["a", "b"]), "a and b");
  assert.ok(roadmap[0].text.includes(listed(comingTests)));
  assert.match(validationGate, /^Next milestone:/);
  for (const stage of roadmap) assert.doesNotMatch(stage.title, /&/);
});

test("a hero clip the visitor paused is never resumed by the keeper", async () => {
  // The keeper tries at most once a second, counted from the clock's start, so the test waits for the clock's first second.
  while (performance.now() < 1100) await new Promise((resolve) => setTimeout(resolve, 50));
  const handlers: Record<string, () => void> = {};
  let plays = 0;
  const video = {
    currentSrc: "/media/hero.mp4", paused: true, currentTime: 3,
    play: () => { plays += 1; return Promise.resolve(); },
    addEventListener: (type: string, handler: () => void) => { handlers[type] = handler; },
    removeEventListener: () => {},
  } as unknown as HTMLVideoElement;
  const page = globalThis as unknown as { document?: unknown };
  const before = page.document;
  page.document = { visibilityState: "visible", addEventListener: () => {}, removeEventListener: () => {} };
  try {
    let held = true;
    const stop = keepPlaying(video, () => held);
    handlers.pause();
    handlers.ended();
    assert.equal(plays, 0);
    held = false;
    handlers.pause();
    assert.equal(plays, 1);
    stop();
  } finally {
    page.document = before;
  }
});
