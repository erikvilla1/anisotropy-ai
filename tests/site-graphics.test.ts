import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import * as content from "../lib/site-content";
import { HELD, LIGHT, lightAt, OBJECT, STAGE, stageAt } from "../lib/site-graphics";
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
  const stage = readFileSync("components/site/stage.tsx", "utf8");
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
  assert.match(sheet, /\.an-object \{\s+position: relative;\s+width: var\(--object-w\);\s+aspect-ratio: 6\.1 \/ 5\.7;/);
  assert.match(sheet, /--object-w: min\(70vw, 40svh, 440px\);/);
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
  const stage = readFileSync("components/site/stage.tsx", "utf8");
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
  const stage = readFileSync("components/site/stage.tsx", "utf8");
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
  // the object's shadow is not part of what leans: it slides the other way
  const sheet = readFileSync("app/site.css", "utf8");
  const shadow = /\.an-object-shadow \{([^}]*)\}/.exec(sheet)?.[1] ?? "";
  assert.match(shadow, /transform: translate\(calc\(-50% \+ var\(--lean-x, 0\) \* -\d+px\), calc\(-50% \+ var\(--lean-y, 0\) \* -\d+px\)\)/);
  assert.match(readFileSync("components/site/stage.tsx", "utf8"), /<span className="an-object-shadow" aria-hidden="true" \/>\s*\{[^}]*\}\s*<div className="an-object-tilt">/);
});

// The lead's review of 2026-12-14 (ADR-0228 amendment 4): the page's first screens are not one long scroll. Since
// amendment 9 (the reference he gave on 2026-12-22) the first window is all picture, and on a wide window it is held
// while the scroll takes that picture away. The lead, the same day, of the reference's first scroll: "lets make the
// anisotropy logo follow what this one does when scroll, except doesnt rotate along y axis. and then it can be the 3d
// carbon fiber version of itself."; and of the screen it lands on: "this background can be the stress gradient we been
// using".

test("the held stage: the picture draws in and goes up, the mark stays and becomes the triangle in carbon, then the name's words, and at the end the blue goes to black", () => {
  for (const [from, to] of [STAGE.shut, STAGE.lift, STAGE.turn, STAGE.dusk]) assert.ok(from >= 0 && to > from && to <= 1);
  assert.ok(STAGE.shut[0] > 0 && STAGE.shut[0] < 0.1, "the first window stands for the first of the scroll, and not for long");
  assert.ok(STAGE.lift[0] >= STAGE.shut[0] && STAGE.lift[1] >= STAGE.shut[1], "the picture draws in first, and is still going up when it has");
  assert.ok(STAGE.turn[0] > STAGE.shut[0] && STAGE.turn[0] < STAGE.lift[1], "the mark starts to change while the picture is still in the window");
  assert.ok(STAGE.words >= STAGE.lift[1] && STAGE.words <= STAGE.turn[1], "the words come once the picture is gone, as the triangle arrives");
  assert.ok(STAGE.turn[1] <= 0.7 && STAGE.dusk[0] >= STAGE.turn[1] + 0.2, "the name's screen then stands whole, in its blue, for a good part of the stage");
  assert.equal(STAGE.dusk[1], 1, "and is black only where the stage ends");
  assert.deepEqual(stageAt(0), { shut: 0, lift: 0, turn: 0, dusk: 0, frame: 0 });
  assert.deepEqual(stageAt(1), { shut: 1, lift: 1, turn: 1, dusk: 1, frame: 1 });
  assert.deepEqual(stageAt(-3), stageAt(0));
  assert.deepEqual(stageAt(7), stageAt(1));
  // nothing goes back as the page goes on
  let before = stageAt(0);
  for (let step = 1; step <= 200; step++) {
    const now = stageAt(step / 200);
    assert.ok(now.shut >= before.shut && now.lift >= before.lift && now.turn >= before.turn && now.dusk >= before.dusk && now.frame >= before.frame);
    for (const value of [now.shut, now.lift, now.turn, now.dusk]) assert.ok(value >= 0 && value <= 1);
    before = now;
  }
  assert.equal(stageAt(STAGE.words - 1e-6).frame, 0);
  assert.equal(stageAt(STAGE.words).frame, 1);
  assert.ok(STAGE.follow > 0 && STAGE.follow < 1);
  // the stage and the stylesheet hold the window in the same windows
  const sheet = readFileSync("app/site.css", "utf8");
  assert.ok(sheet.includes(`@media ${HELD} and (prefers-reduced-motion: no-preference) {`), "app/site.css holds the stage where lib/site-graphics.ts says");
  const tall = Number(/\.an-js \.an-stage \{[^}]*?height: (\d+)svh;/.exec(sheet)?.[1]);
  assert.ok(tall >= 280 && tall <= 380, `the stage is ${tall}svh tall`);
  const stage = readFileSync("components/site/stage.tsx", "utf8");
  assert.match(stage, /window\.matchMedia\(HELD\)/);
  assert.match(stage, /const at = stageAt\(shown\);/);
  assert.match(stage, /stage\.dataset\.frame = String\(at\.frame\)/);
  for (const said of ["--shut", "--lift", "--turn", "--dusk"]) assert.ok(stage.includes(`stage.style.setProperty("${said}", at.${said.slice(2)}.toFixed(4));`), said);
  // the picture draws in to a card and goes up out of the window, and is gone when the name's words are due
  const held = sheet.slice(sheet.indexOf("/* ---------- the held stage"), sheet.indexOf("/* ---------- the walk through a repair"));
  assert.match(held, /\.an-js \.an-stage \.an-hero-card \{\s+z-index: 1;\s+transform: translateY\(calc\(var\(--lift\) \* -100svh\)\) scale\(calc\(1 - var\(--shut\) \* 0\.4\)\);/);
  assert.match(held, /\.an-js \.an-stage\[data-frame="1"\] \.an-hero-card \{\s+visibility: hidden;/);
  assert.match(held, /\.an-js \.an-stage\[data-frame="1"\] \.an-name-words > \* \{\s+opacity: 1;/);
  // the mark is not part of that card: it stays on the triangle's middle, and the two change places at one size, the
  // one going as the other comes
  const home = readFileSync("components/site/home.tsx", "utf8");
  const card = /<div className="an-hero-card">([\s\S]*?)<h1 className="an-hero-title"/.exec(home)?.[1] ?? "none";
  assert.doesNotMatch(card, /an-hero-mark|an-hero-title|an-hero-lede/, "the card is the picture alone");
  assert.match(home, /<span className="an-hero-mark" aria-hidden="true">\s+<i \/>\s+<\/span>/);
  assert.match(held, /--grown: calc\(var\(--mark-s, [\d.]+\) \+ \(1 - var\(--mark-s, [\d.]+\)\) \* var\(--turn\)\);/);
  assert.match(held, /\.an-js \.an-stage \.an-hero-mark \{\s+top: var\(--object-y, 46%\);\s+scale: calc\(var\(--grown\) \/ var\(--mark-s, [\d.]+\)\);\s+opacity: clamp\(0, calc\(1 - var\(--turn\) \* 5\), 1\);/);
  assert.match(held, /\.an-js \.an-stage \.an-object-frame \{\s+transform-origin: 49\.97% 41\.7%;\s+scale: var\(--grown\);\s+opacity: clamp\(0, calc\(var\(--turn\) \* 5\), 1\);/);
  assert.match(held, /\.an-js \.an-stage \.an-object-field \{\s+scale: var\(--grown\);/);
  assert.match(stage, /stage\.style\.setProperty\("--mark-s", \(mark \/ \(OBJECT\.wide \* at\.width\)\)\.toFixed\(4\)\);/);
  // it does not turn: nothing on the held stage is rotated by the scroll
  assert.doesNotMatch(held.replace(/\/\*[\s\S]*?\*\//g, ""), /rotate/);
  // at the stage's end the blue goes to the black of the section after it
  assert.match(held, /\.an-js \.an-stage \.an-name::after \{[^}]*background: #000000;\s+opacity: var\(--dusk\);/);
});

test("the name's screen is a stress plot's blue, with the stress round a hole of the triangle's own shape laid under the triangle", () => {
  const sheet = readFileSync("app/site.css", "utf8");
  const media = readFileSync("lib/site-media.ts", "utf8");
  assert.ok(media.includes('import ground from "@/public/assets/site/field-ground.webp";'), "imported, so the build serves it from the folder the sign-in lets through");
  assert.ok(existsSync("public/assets/site/field-ground.webp"));
  const stage = readFileSync("components/site/stage.tsx", "utf8");
  assert.match(stage, /<img className="an-object-field" src=\{fieldGround\.src\} width=\{fieldGround\.width\} height=\{fieldGround\.height\} alt="" /);
  // the picture is laid by the triangle's middle in its render: the script that draws it, the stylesheet and the stage
  // have the same two numbers
  const fields = readFileSync("scripts/site-fields.py", "utf8");
  assert.ok(fields.includes(`MIDDLE = (${OBJECT.across}, ${OBJECT.down})`), "scripts/site-fields.py");
  const [across, down] = [`${(OBJECT.across * 100).toFixed(2)}%`, `${(OBJECT.down * 100).toFixed(1)}%`];
  assert.match(sheet, new RegExp(`\\.an-object-field \\{\\s+position: absolute;\\s+left: ${across.replace(".", "\\.")};\\s+top: ${down.replace(".", "\\.")};`));
  assert.ok(sheet.includes(`transform-origin: ${across} ${down};`));
  assert.ok(OBJECT.wide > 0.8 && OBJECT.wide < 0.9);
  // it is worked out for the triangle's own outline, not drawn by hand
  assert.match(fields, /alpha = Image\.open\(OUT \/ "tribar-photo\.webp"\)\.getchannel\("A"\)/);
  assert.match(fields, /spsolve\(matrix, right\)/);
  // the screen's ground is the plot's blue, and its words are white
  const name = /\n\.an-name \{([^}]*)\}/.exec(sheet)?.[1] ?? "";
  assert.match(name, /background: linear-gradient\(118deg, var\(--an-plot-deep\) 0%, var\(--an-plot\) 46%, #0d2cff 100%\);/);
  assert.match(name, /color: #ffffff;/);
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

test("the header takes the light ink where its middle line is inside one of the page's dark grounds", () => {
  const grounds = [{ top: 900, bottom: 1800 }, { top: 2600, bottom: 3000 }];
  assert.equal(overDarkGround(38, grounds), false);
  assert.equal(overDarkGround(38, [{ top: -500, bottom: 400 }]), true);
  assert.equal(overDarkGround(38, [{ top: 38, bottom: 400 }]), true, "from the line where the ground begins");
  assert.equal(overDarkGround(38, [{ top: -500, bottom: 38 }]), false, "and not on the line where it ends");
  assert.equal(overDarkGround(38, []), false);
  const shell = readFileSync("components/site-shell.tsx", "utf8");
  assert.match(shell, /const onHome = isPublicPath\(pathname\);/);
  assert.match(shell, /useHeaderGround\(header, onHome\)/, "only on the public page");
  // every dark section says so itself, and the page's foot is one
  assert.match(shell, /const DARK_GROUNDS = '\[data-an-ground="dark"\], \.an-footer';/);
  const page = readFileSync("components/site/home.tsx", "utf8");
  for (const id of ["top", "name", "repair", "problem", "services", "industries"]) assert.match(page, new RegExp(`<section className="[^"]*" id="${id}"[^>]*data-an-ground="dark">`), id);
  for (const id of ["approach", "team", "contact"]) assert.doesNotMatch(page, new RegExp(`id="${id}"[^>]*data-an-ground`), id);
  // the stage is dark all through, the first window's picture and then the plot's blue, so it never changes a ground
  assert.doesNotMatch(readFileSync("components/site/stage.tsx", "utf8"), /anGround|an:ground/);
  assert.doesNotMatch(shell, /an:ground/);
  const sheet = readFileSync("app/site.css", "utf8");
  assert.match(sheet, /\.an-header\[data-ground="dark"\],\s+\.an-header\[data-menu="open"\] \{\s+color: var\(--an-snow\);/);
  // the header has no ground on the public page, so its logo leaves on the way down and no title passes under it
  assert.match(sheet, /\.an-header:not\(\.is-plain\):not\(\[data-menu="open"\]\)\[data-scroll="away"\] \.wordmark,/);
});

// The lead, 2026-12-22, of the page's colour: "instead of blue, lets use the spectrum as seen in stress analysis", and,
// asked how loud, "I dont want it to be too strong and bold" (ADR-0228 amendments 9 and 10). The scale is a line on this page,
// but for the two screens he then asked to be "the stress gradient", "blue colored": the opening, and the screen the
// first window opens into. Those two are a stress plot, blue with the scale's colours in it.

test("the one colour is an analysis's scale, low to high: a line, a ring or a dot, and a plot on the opening and the name's screen alone", () => {
  const sheet = readFileSync("app/site.css", "utf8");
  const tones = [1, 2, 3, 4, 5, 6, 7].map((n) => new RegExp(`--an-s${n}: (#[0-9a-f]{6});`).exec(sheet)?.[1]);
  assert.ok(tones.every(Boolean), "seven tones");
  assert.equal(new Set(tones).size, 7);
  // low is violet and blue, high is orange and red: by which of red and blue is the stronger
  const part = (tone: string, at: number) => Number.parseInt(tone.slice(at, at + 2), 16);
  assert.ok(part(tones[1]!, 5) > part(tones[1]!, 1), "the low end is blue");
  assert.ok(part(tones[6]!, 1) > part(tones[6]!, 5), "the high end is red");
  assert.match(sheet, /--an-scale: linear-gradient\(90deg, var\(--an-s1\) 0%, .* var\(--an-s7\) 100%\);/);
  // the blue is a plot's ground and nothing else: it is named once, and only the opening's halves and the name's screen
  // are laid with it; no title is filled with colour
  assert.doesNotMatch(sheet, /--an-blue/);
  assert.equal(sheet.match(/#1418f0/gi)?.length, 1);
  assert.match(sheet, /--an-plot: #1418f0;/);
  const plots = Array.from(sheet.matchAll(/([^{}]*)\{[^{}]*var\(--an-plot\)[^{}]*\}/g), ([, selector]) => selector.replace(/\/\*[\s\S]*?\*\//g, "").trim());
  assert.deepEqual(plots, [".an-loader::before,\n.an-loader::after", ".an-name"]);
  assert.doesNotMatch(sheet, /background-clip: text;[^}]*\}\s*\.an-word|\.an-word[^{]*\{[^}]*background-clip: text/);
  // a title's last words stand over a line in the scale, a few pixels thick at most
  assert.match(sheet, /\.an-accent-run \{\s+background: var\(--an-scale\) 0 100% \/ 100% var\(--an-line\) no-repeat;/);
  assert.match(sheet, /--an-line: clamp\(2px, [\d.]+em, 4px\);/);
  // no ground is the scale: wherever it is a background, it is cut to a line a few pixels thick or masked to a ring
  for (const [rule] of sheet.matchAll(/[^{}]*\{[^{}]*var\(--an-scale\)[^{}]*\}/g)) {
    assert.match(rule, /--an-scale: linear-gradient|\/ 100% (var\(--an-line\)|\d(\.\d)?px)|background-size: \d+% [\d.]+px|height: \dpx;/, rule.trim().slice(0, 90));
  }
  // every title's accent is the end of its title
  for (const part of [content.problem, content.servicesIntro, content.repair, content.industriesIntro, content.approach, content.teamIntro, content.contact]) {
    assert.ok(part.accent.length > 0 && part.title.endsWith(part.accent) && part.title.length > part.accent.length, part.title);
    const [plain, last] = content.accentOf(part.title, part.accent);
    assert.equal(`${plain} ${last}`, part.title);
  }
  assert.deepEqual(content.accentOf("A title.", ""), ["A title.", ""]);
  assert.deepEqual(content.accentOf("A title.", "not its end"), ["A title.", ""]);
});
