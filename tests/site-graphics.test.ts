import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import * as content from "../lib/site-content";
import { BEATS, beatAt, frameAt, HELD, LIGHT, lightAt } from "../lib/site-graphics";
import { overDarkGround } from "../components/header-scroll";

// The hero's triangle is a picture (ADR-0228 amendment 6). The lead, 2026-12-14, of the scene drawn live: "it looks kinda
// cartoonish still"; of the generated photograph put in its place he said the same day that it looked wrong (read: a
// thick ring with ply edges is not the logo's mark); shown a path-traced render of the logo's own triangle beside the
// live scene, he chose "Use the new render". The live scene, its cloth and its still are gone.

test("the hero's triangle is a studio render the build serves itself, there before any script, and nothing of the live scene is left", () => {
  const media = readFileSync("lib/site-media.ts", "utf8");
  for (const name of ["tribar-photo", "tribar-photo-left", "tribar-photo-right", "tribar-photo-up", "tribar-photo-down"]) {
    assert.ok(media.includes(`from "@/public/assets/site/${name}.webp"`), `${name} is imported, so the build serves it from the folder the sign-in lets through`);
    assert.ok(existsSync(`public/assets/site/${name}.webp`), name);
  }
  for (const gone of ["components/site/tribar.tsx", "public/assets/site/tribar.webp", "public/assets/site/tribar-photo.mp4", "public/assets/site/weave-tone.webp", "public/assets/site/weave-normal.webp", "public/assets/site/weave-grain.png", "scripts/site-weave.py"]) {
    assert.ok(!existsSync(gone), gone);
  }
  const stage = readFileSync("components/site/hero.tsx", "utf8");
  // the first picture is in the component's own markup, under no condition: the server's page has it
  assert.match(stage, /<img className="an-object-photo" src=\{tribarPhoto\.src\}/);
  assert.doesNotMatch(stage, /dynamic\(|three|canvas|WebGL|triangle=|\?triangle/i, "no scene, and no switch between two objects");
  assert.doesNotMatch(stage, /["'`]\/assets\//, "it fetches no picture by a path of its own");
  // The render is the logo's triangle (scripts/site-tribar-render.py): three equal beams seen along (1, 1, 1), in a
  // picture of 6.1 by 5.7 beam sides, which is the frame app/site.css sizes.
  const render = readFileSync("scripts/site-tribar-render.py", "utf8");
  assert.match(render, /^W = 1\.0 /m);
  assert.match(render, /^L = 5\.0 /m);
  assert.match(render, /^FRAME = \(6\.1, 5\.7\)$/m);
  assert.match(render, /EYE = Vector\(\(1, 1, 1\)\)\.normalized\(\)/);
  assert.match(render, /UP = Vector\(\(0, 1, -1\)\)\.normalized\(\)/);
  // The logo's mark is drawn wider than that view gives, which is 2 to the root of 3; the object is made wider by as
  // much, across the view's direction, so its outline is the mark's.
  const mark = /viewBox="[\d.]+ [\d.]+ ([\d.]+) ([\d.]+)"/.exec(readFileSync("public/assets/brand/anisotropy-triangle.svg", "utf8"));
  const wide = Number(/^WIDE = ([\d.]+)$/m.exec(render)?.[1]);
  assert.ok(mark && Math.abs(Number(mark[1]) / Number(mark[2]) / (2 / Math.sqrt(3)) - wide) < 0.01, `${wide}`);
  assert.match(render, /vert\.co = seen \+ SIDE \* \(\(WIDE - 1\) \* seen\.dot\(SIDE\)\)/);
  const sheet = readFileSync("app/site.css", "utf8");
  assert.match(sheet, /--wide: min\(86cqw, var\(--room\) \* 0\.84 \* 6\.1 \/ 5\.7\);/);
  // every beam is the full length, into the corner, and the cloth is laid by place: a 2x2 twill repeats every four
  // tows, and a beam's side holds a whole number of repeats, so the cloth meets itself at every joint
  const tows = Number(/^TOWS = (\d+) /m.exec(render)?.[1]);
  const held = Number(/^WEAVE_TOWS = (\d+) /m.exec(render)?.[1]);
  assert.ok(tows > 0 && tows % 4 === 0 && held % 4 === 0);
  // no piece of it shadows or mirrors another, and every light is the same along the view: the corner that cannot be
  // built is lit as the two that can
  assert.match(render, /part\.visible_shadow = part\.visible_glossy = part\.visible_diffuse = part\.visible_transmission = False/);
  assert.match(render, /corners = \[middle - across \* half - EYE \* far, middle \+ across \* half - EYE \* far, middle \+ across \* half \+ EYE \* far, middle - across \* half \+ EYE \* far\]/);
});

// The lead, 2026-12-14, after the turn of amendments 2 and 4: "the rotation animation looks stupid so get rid of it"
// (ADR-0228 amendment 5), and of the scene that tipped toward the pointer and opened: "why is it split? its a penrose
// triangle so its all connected". A picture cannot open. It leans a few degrees to the pointer and does nothing else.

test("the object does not turn or come apart: it is one picture that leans a few degrees to the pointer, and the page's scroll moves nothing in it", () => {
  const sheet = readFileSync("app/site.css", "utf8");
  const tilt = /\.an-object-tilt \{([^}]*)\}/.exec(sheet)?.[1] ?? "";
  assert.match(tilt, /transform: perspective\(1400px\) rotateY\(calc\(var\(--lean-x, 0\) \* -[\d.]+deg\)\) rotateX\(calc\(var\(--lean-y, 0\) \* [\d.]+deg\)\);/);
  assert.doesNotMatch(tilt, /rotateZ|rotate\(|--stage-p|--beat/);
  const [across, down] = [/--lean-x, 0\) \* -([\d.]+)deg/.exec(tilt)?.[1], /--lean-y, 0\) \* ([\d.]+)deg/.exec(tilt)?.[1]].map(Number);
  assert.ok(across > 0 && across <= 6 && down > 0 && down <= 6, "it leans by a few degrees at most");
  // every picture of it is inside the one thing that leans, so they lean as one
  const stage = readFileSync("components/site/hero.tsx", "utf8");
  const held = stage.slice(stage.indexOf('<div className="an-object-tilt">'));
  assert.equal((stage.match(/className="an-object-photo/g) ?? []).length, 2);
  assert.equal((held.match(/className="an-object-photo/g) ?? []).length, 2);
  const graphics = readFileSync("lib/site-graphics.ts", "utf8");
  assert.doesNotMatch(graphics, /turnsAt|clockAfter|leanAt|drawsInSoftware|\bROUND\b|\bREST\b|\bTURN\b/);
});

// On the card where he chose the render, the lead was promised "a light that glides over the carbon as the cursor moves".
// The light is four more renders of the same picture, each with the studio moved one way, laid over the first.

test("the light goes with the pointer: each moved picture is shown as far as the light is that way, and the two ways add", () => {
  assert.deepEqual(lightAt(0, 0), { left: 0, right: 0, up: 0, down: 0 }, "with the light at rest it is the first picture alone");
  assert.ok(LIGHT.reach > 0.5 && LIGHT.reach < 1 && LIGHT.drift > 0 && LIGHT.drift <= 0.35 && LIGHT.slow.every((rate) => rate > 0 && rate < 1));
  for (const [x, y] of [[1, 0], [-1, 0], [0, 1], [0, -1], [0.4, 0.3], [-0.6, 0.7], [0.2, -0.9], [-1, -1], [1, 1], [0.05, 0]]) {
    const shown = lightAt(x, y);
    for (const share of Object.values(shown)) assert.ok(share >= 0 && share <= 1, `${x}, ${y}`);
    // never two opposite ways at once, and the pointer's own side
    assert.ok(shown.left === 0 || shown.right === 0);
    assert.ok(shown.up === 0 || shown.down === 0);
    assert.equal(shown.right > 0, x > 0);
    assert.equal(shown.left > 0, x < 0);
    assert.equal(shown.down > 0, y > 0);
    assert.equal(shown.up > 0, y < 0);
    // The up or down picture lies over the left or right one. What is seen of the first picture's change each way is
    // then as much as was asked: |y| of the one, and of the other what comes through it, |x|, up to all of it.
    const [askedX, askedY] = [Math.min(Math.abs(x), LIGHT.reach), Math.min(Math.abs(y), LIGHT.reach)];
    const [under, over] = [shown.left + shown.right, shown.up + shown.down];
    assert.ok(Math.abs(over - askedY) < 1e-12);
    assert.ok(Math.abs(under * (1 - over) - Math.min(askedX, 1 - over)) < 1e-12, `${x}, ${y}`);
  }
  // the stage lays them in that order, hides them until they have loaded, and fetches them only for a pointer that hovers
  const stage = readFileSync("components/site/hero.tsx", "utf8");
  assert.match(stage, /const SIDES = \["left", "right", "up", "down"\] as const;/);
  assert.match(stage, /matchMedia\("\(hover: hover\) and \(pointer: fine\)"\)/);
  assert.match(stage, /const follows = !still && /);
  assert.match(stage, /picture\.complete && picture\.naturalWidth > 0 \? light\[side\]\.toFixed\(3\) : "0"/);
  assert.match(readFileSync("app/site.css", "utf8"), /\.an-object-light \{\s+opacity: 0;\s+\}/);
});

// The lead, 2026-12-15, of the render on the page: "this should be 3 dimensional too. its 2d flat rn" (ADR-0228
// amendment 8). It was lit from below and evenly. The render is the same shape, lit to read as a solid.

test("the triangle is lit as a solid: three tones from the upper left, a shaded corner on each beam, a ground it stands apart from", () => {
  const render = readFileSync("scripts/site-tribar-render.py", "utf8");
  // the faces that look up take the most light, the faces that look left less, the faces that look down the least:
  // from far off, and from the soft boxes
  const far = [...render.matchAll(/^    "([xyz])": \{"strip": \(([\d.]+),/gm)].map((found) => [found[1], Number(found[2])] as const);
  const strip = Object.fromEntries(far);
  assert.equal(far.length, 3);
  assert.ok(strip.y > strip.x && strip.x > strip.z && strip.z > 0, JSON.stringify(strip));
  const boxes = [...render.matchAll(/^    \{"toward": (-?\d+), .*"power": ([\d.]+),/gm)].map((found) => [Number(found[1]), Number(found[2])]);
  assert.deepEqual(boxes.map(([toward]) => toward), [60, 180, -60], "one box to a kind of face: up and right, left, down and right");
  assert.ok(boxes[0][1] > boxes[1][1] && boxes[1][1] > boxes[2][1]);
  // a box gives its light and hides nothing, so the far light and the boxes add without an edge between them
  assert.match(render, /ShaderNodeBsdfTransparent/);
  // the corner's shade is worked out from where a point is along its own beam; nothing is traced between the pieces,
  // so the corner that cannot be built is shaded as the two that can
  assert.match(render, /^NOOK = [\d.]+$/m);
  assert.match(render, /corner\.uv_map = "nook"/);
  assert.match(render, /part\.visible_shadow = part\.visible_glossy = part\.visible_diffuse = part\.visible_transmission = False/);
  // the ground's shadow is not part of what leans: it slides the other way
  const sheet = readFileSync("app/site.css", "utf8");
  const shadow = /\.an-object-shadow \{([^}]*)\}/.exec(sheet)?.[1] ?? "";
  assert.match(shadow, /transform: translateX\(calc\(-50% \+ var\(--lean-x, 0\) \* -\d+px\)\)/);
  assert.match(readFileSync("components/site/hero.tsx", "utf8"), /<span className="an-object-shadow" aria-hidden="true" \/>\s*\{[^}]*\}\s*<div className="an-object-tilt">/);
});

// The lead's review of 2026-12-14 (ADR-0228 amendment 4): the hero and the problem are not one long scroll. On a wide
// window the stage is held, and its words change in place at the beats of the scroll.

test("the held stage's beats: the hero first, then the problem's statement, then one line of the problem at a time", () => {
  const { problem } = content;
  assert.equal(BEATS.length, 1 + problem.headaches.length, "a beat for the statement and one for each line");
  for (let index = 1; index < BEATS.length; index++) assert.ok(BEATS[index] > BEATS[index - 1]);
  assert.ok(BEATS[0] > 0.04 && BEATS[0] < 0.2, "the hero holds for the first of the scroll, and not for long");
  assert.ok(BEATS[BEATS.length - 1] < 0.85, "the last line is in well before the stage lets go");
  assert.equal(beatAt(0), 0);
  assert.equal(beatAt(BEATS[0] - 1e-6), 0);
  assert.equal(beatAt(BEATS[0]), 1);
  assert.equal(beatAt(1), BEATS.length);
  assert.deepEqual([0, 1, 2, 3, BEATS.length].map(frameAt), [0, 1, 2, 2, 2]);
  // the stage and the stylesheet hold the window in the same windows
  const sheet = readFileSync("app/site.css", "utf8");
  assert.ok(sheet.includes(`@media ${HELD} and (prefers-reduced-motion: no-preference) {`), "app/site.css holds the stage where lib/site-graphics.ts says");
  const stage = readFileSync("components/site/hero.tsx", "utf8");
  assert.match(stage, /window\.matchMedia\(HELD\)/);
  assert.match(stage, /stage\.dataset\.frame = String\(frameAt\(beat\)\)/);
});

// The lead, 2026-12-14, of the problem's four lines standing together: "theres just too much text here" (ADR-0228
// amendment 5). One line stands at a time, so each needs enough of the scroll to itself to be read.

test("one line of the problem stands at a time, and each has a good share of the scroll to itself", () => {
  const sheet = readFileSync("app/site.css", "utf8");
  const tall = Number(/\.an-js \.an-stage \{[^}]*?height: (\d+)svh;/.exec(sheet)?.[1]);
  assert.ok(tall >= 300 && tall <= 400, `the stage is ${tall}svh tall`);
  const span = tall / 100 - 1; // the scroll the frames are played by, in windows
  const lines = BEATS.slice(1);
  for (let index = 0; index < lines.length; index++) {
    const share = ((lines[index + 1] ?? 1) - lines[index]) * span;
    assert.ok(share >= 0.38, `line ${index + 1} stands for ${share.toFixed(2)} of a window's height of scroll`);
  }
  // the lines lie in one place, and which stands is worked out from the beat: none before the third frame, one after
  assert.match(sheet, /--from: calc\(var\(--beat\) - 2 - var\(--k, 0\)\);/);
  assert.match(sheet, /--away: clamp\(0, max\(var\(--from\), -1 \* var\(--from\)\), 1\);/);
  assert.match(sheet, /\.an-js \.an-stage \.an-headache \{\s+grid-area: 1 \/ 1;/);
  assert.match(sheet, /\.an-js \.an-stage \.an-headache-words\[data-reveal\] \{\s+opacity: calc\(1 - var\(--away\)\);/);
  const away = (beat: number, line: number) => Math.min(1, Math.abs(beat - 2 - line));
  for (let beat = 0; beat <= BEATS.length; beat++) {
    const standing = [0, 1, 2, 3].filter((line) => away(beat, line) === 0);
    assert.deepEqual(standing, beat >= 2 ? [beat - 2] : [], `beat ${beat}`);
  }
  // off the held stage (a phone, reduced motion, no script) the four stand as a plain list
  assert.match(sheet, /\.an-problem-again,\s+\.an-problem-count \{\s+display: none;/);
});

// With the turn gone the lead was asked what should stand beside the problem, and chose "A picture for each problem" on
// 2026-12-14: "Each problem brings its own photo or loop on the right. That screen fades to black, because the pictures
// sit on black, and the triangle stays in the hero only." (ADR-0228 amendment 7.)

test("the problem stands on black with a picture of its own beside the statement and beside each line, and the triangle is the hero's alone", () => {
  // every line names its picture, and no two are the same
  const named = [content.problem.picture, ...content.problem.headaches.map((line) => line.picture)];
  assert.equal(named.length, 5);
  assert.equal(new Set(named).size, named.length);
  // each is one of the build's own pictures, with words for a reader that speaks the page
  const media = readFileSync("lib/site-media.ts", "utf8");
  const table = /export const problemPictures: Readonly<Record<ProblemPicture, Render>> = \{([^}]*(?:\{[^}]*\}[^}]*)*)\};/.exec(media)?.[1] ?? "";
  for (const name of named) assert.match(table, new RegExp(`\\b${name}: \\{ \\.\\.\\.\\w+, alt: "[^"]{20,}" \\}`), name);
  for (const file of ["problem-direction", "problem-damage", "problem-indication", "problem-waiting", "micrograph-wide"]) {
    assert.ok(media.includes(`from "@/public/assets/site/${file}.webp"`), file);
    assert.ok(existsSync(`public/assets/site/${file}.webp`), file);
  }
  // the page puts the statement's beside the statement and each line's in the line, and the section is one of the
  // pictures' black grounds
  const page = readFileSync("components/site/home.tsx", "utf8");
  assert.match(page, /<section className="an-problem an-night" id="problem"/);
  assert.match(page, /<ProblemFigure render=\{problemPictures\[problem\.picture\]\} name=\{problem\.picture\} \/>/);
  assert.match(page, /<li key=\{item\.pain\} className="an-headache"[^>]*>\s*<ProblemFigure render=\{problemPictures\[item\.picture\]\} name=\{item\.picture\} \/>/);
  // On the held stage the screen fades to black from the problem's first frame, the triangle is taken away under it,
  // and a line's picture is seen as far as its line is.
  const sheet = readFileSync("app/site.css", "utf8");
  assert.match(sheet, /\.an-js \.an-stage > \.an-problem \{[^}]*background: rgba\(0, 0, 0, 0\);\s+transition: background-color [\d.]+s ease;/);
  assert.match(sheet, /\.an-js \.an-stage\[data-frame="1"\] > \.an-problem,\s+\.an-js \.an-stage\[data-frame="2"\] > \.an-problem \{\s+background-color: #000000;/);
  assert.match(sheet, /\.an-js \.an-stage\[data-frame="1"\] > \.an-object,\s+\.an-js \.an-stage\[data-frame="2"\] > \.an-object \{\s+visibility: hidden;/);
  assert.match(sheet, /\.an-js \.an-stage \.an-headache \.an-problem-figure\[data-reveal\] \{\s+opacity: calc\(1 - var\(--away\)\);/);
  assert.match(sheet, /\.an-js \.an-stage\[data-frame="1"\] \.an-problem-say \.an-problem-figure\[data-reveal\] \{\s+opacity: 1;/);
  // in the plain run the triangle stays in the hero's row and the problem has the page's whole width under it
  assert.match(sheet, /\.an-object \{\s+grid-column: 2;\s+grid-row: 1;\s+height: 100svh;/);
  assert.match(sheet, /\.an-problem \{\s+grid-column: 1 \/ -1;\s+grid-row: 2;/);
  // the header's bar reads the held stage's black from the scroll, as the stage does
  const shell = readFileSync("components/site-shell.tsx", "utf8");
  assert.match(shell, /frameAt\(beatAt\(through\)\) > 0 \? \{ top: around\.top, bottom: around\.bottom \}/);
});

// The lead's recording of 2026-12-14 ("the text that animates here on this page glitches", ADR-0228 amendment 5): the
// words were hidden for their entrance by the page's script, after the browser had already drawn them, so a refresh
// showed them and took them away again. They are hidden before the first paint now.

test("the page's words are made ready for their entrance before the first paint, and shown plainly if the script never comes", () => {
  const layout = readFileSync("app/layout.tsx", "utf8");
  assert.match(layout, /d\.classList\.add\("an-js"\)/, "a script in the head sets the mark the stylesheet hides by");
  assert.match(layout, /if\(!d\.hasAttribute\("data-an-live"\)\)d\.classList\.remove\("an-js"\)/, "and takes it away if the page's script has not taken over");
  assert.match(layout, /<script dangerouslySetInnerHTML=\{\{ __html: armScript \}\} \/>/);
  assert.ok(layout.indexOf("armScript }}") < layout.indexOf("</head>"), "in the head, so before anything is drawn");
  const wait = Number(/const ARM_WAIT = (\d+);/.exec(layout)?.[1]);
  assert.ok(wait >= 4000 && wait <= 12000, `${wait} ms`);
  const motion = readFileSync("components/site/motion.tsx", "utf8");
  assert.match(motion, /root\.dataset\.anLive = ""/, "the page's script takes the mark over");
  assert.doesNotMatch(motion, /classList\.remove\("an-js"\)/, "and never takes it away: a second run of the effect would show every word at once");
  const sheet = readFileSync("app/site.css", "utf8");
  assert.match(sheet, /\.an-arming \.an-site \*/, "where the mark was not set in time, the words are hidden without a fade");
});

test("the bar is black where its middle line is inside one of the page's dark grounds", () => {
  const grounds = [{ top: 900, bottom: 1800 }, { top: 2600, bottom: 3000 }];
  assert.equal(overDarkGround(38, grounds), false);
  assert.equal(overDarkGround(38, [{ top: -500, bottom: 400 }]), true);
  assert.equal(overDarkGround(38, [{ top: 38, bottom: 400 }]), true, "from the line where the ground begins");
  assert.equal(overDarkGround(38, [{ top: -500, bottom: 38 }]), false, "and not on the line where it ends");
  assert.equal(overDarkGround(38, []), false);
  const shell = readFileSync("components/site-shell.tsx", "utf8");
  assert.match(shell, /useHeaderGround\(header, isPublicPath\(pathname\)\)/, "only on the public page");
  const sheet = readFileSync("app/site.css", "utf8");
  assert.match(sheet, /\.an-header\[data-ground="dark"\]\[data-scroll="shown"\]/);
});
