import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import * as content from "../lib/site-content";
import { BEATS, beatAt, drawsInSoftware, frameAt, HELD, LEAN, leanAt } from "../lib/site-graphics";
import { overDarkGround } from "../components/header-scroll";

// The public page's live object is drawn only where the graphics hardware draws WebGL (ADR-0228 amendment 1). In software it
// came at 2 frames a second in a headless Chromium and the page scrolled at that rate (2026-12-13); such a browser keeps
// the still picture.

test("a renderer that draws in software is told from one that draws with the graphics hardware, by the name the browser gives", () => {
  for (const name of [
    "ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)", // headless Chromium, read on 2026-12-13
    "Google SwiftShader",
    "llvmpipe (LLVM 15.0.7, 256 bits)",
    "Mesa/X.org, llvmpipe, or similar",
    "softpipe",
    "ANGLE (Microsoft, Microsoft Basic Render Driver Direct3D11 vs_5_0 ps_5_0)",
    "Apple Software Renderer",
  ]) assert.equal(drawsInSoftware(name), true, name);
  for (const name of [
    "ANGLE (Apple, ANGLE Metal Renderer: Apple M2, Unspecified Version)",
    "ANGLE (Intel, Intel(R) Iris(R) Xe Graphics Direct3D11 vs_5_0 ps_5_0, D3D11)",
    "ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 Direct3D11 vs_5_0 ps_5_0, D3D11)",
    "Apple GPU",
    "Mali-G78",
    "Adreno (TM) 730",
    "WebKit WebGL",
    "",
  ]) assert.equal(drawsInSoftware(name), false, name);
});

test("the stage asks before it mounts the scene, and the scene gives itself up if its first frames come too slowly", () => {
  const stage = readFileSync("components/site/hero.tsx", "utf8");
  assert.match(stage, /failIfMajorPerformanceCaveat: true/);
  assert.match(stage, /drawsInSoftware\(renderer\)/);
  assert.match(stage, /if \(drawnByHardware\(\)\) wait = /, "the scene is mounted only after the question");
  assert.match(stage, /onSlow=\{giveUp\}/);
  const scene = readFileSync("components/site/tribar.tsx", "utf8");
  assert.match(scene, /<Pace onSlow=\{onSlow\} \/>/);
});

// The lead, 2026-12-14, after the turn of amendments 2 and 4: "the rotation animation looks stupid so get rid of it"
// (ADR-0228 amendment 5). The object stands as the logo and leans to the pointer, and that is all it does.

test("the object does not turn: the scene sets one thing, the whole object's lean, and nothing about the page's scroll", () => {
  const scene = readFileSync("components/site/tribar.tsx", "utf8");
  assert.doesNotMatch(scene, /makeRotationAxis|turnsAt|clockAfter|live\.engaged|live\.progress/);
  assert.equal((scene.match(/setFromAxisAngle/g) ?? []).length, 2, "the only turns are the two that lay beam Y and beam Z");
  assert.match(scene, /const lean = leanAt\(nudge\.current\.x, nudge\.current\.y\)/);
  assert.match(scene, /leaned\.current\.matrix\.copy\(FROM_SCREEN\)\.multiply\(leaning\)\.multiply\(TO_SCREEN\);/);
  assert.equal((scene.match(/leaned\.current\.matrix\./g) ?? []).length, 1, "the group's place is set in one place");
  // one group holds every beam, and the frame sets that group's lean and nothing of a beam's own
  assert.equal((scene.match(/ref=\{leaned\}/g) ?? []).length, 1);
  assert.doesNotMatch(scene, /\bLAYUP\b|\bspread\b|live\.pose/, "the plies that parted are gone");
  const graphics = readFileSync("lib/site-graphics.ts", "utf8");
  assert.doesNotMatch(graphics, /turnsAt|clockAfter|\bROUND\b|\bREST\b|\bTURN\b/);
  assert.doesNotMatch(readFileSync("components/site/hero.tsx", "utf8"), /engaged/);
});

// The lead's note of 2026-12-14 on the hero ("why is it split? its a penrose triangle so its all connected", ADR-0228
// amendment 5): the triangle closes from one direction only, and a real tip toward the pointer opened its far corner by
// about a beam's width. The lean that replaced the tip is written in the screen's frame (across, up, toward the eye).

test("the lean to the pointer moves no point of the object by how near the eye it is, so the triangle stays closed", () => {
  const at = (matrix: number[], point: [number, number, number]) => [0, 1, 2].map((row) => matrix[row * 3] * point[0] + matrix[row * 3 + 1] * point[1] + matrix[row * 3 + 2] * point[2]);
  for (const [x, y] of [[0, 0], [1, 1], [1, -1], [-1, 1], [-1, -1], [0.3, -0.8], [1, 0], [0, -1]]) {
    const { matrix, widen } = leanAt(x, y);
    assert.equal(matrix.length, 9);
    // the two ends of the fake corner are one point on the screen and 4 * sqrt(3) apart in depth: they stay one point
    const [far, near] = [at(matrix, [1.2, -0.7, -3.4]), at(matrix, [1.2, -0.7, 3.5])];
    assert.equal(far[0], near[0], `across, pointer at ${x}, ${y}`);
    assert.equal(far[1], near[1], `up, pointer at ${x}, ${y}`);
    assert.ok(near[2] > far[2], "the nearer stays the nearer, so what covers what does not change");
    // it leans no further than a small tip would, and the picture's size slopes by less than a twentieth over the object
    assert.ok(matrix[0] > 0.98 && matrix[0] <= 1 && matrix[4] > 0.99 && matrix[4] <= 1);
    assert.ok(Math.abs(widen[0]) * 3.5 < 0.06 && Math.abs(widen[1]) * 3.5 < 0.06);
    // the side the pointer is on is the side drawn larger, and the faces turn to the light the same way
    assert.equal(Math.sign(-widen[0]), Math.sign(x));
    assert.equal(Math.sign(widen[1]), Math.sign(y));
    assert.equal(Math.sign(-matrix[6]), Math.sign(x));
    assert.equal(Math.sign(matrix[7]), Math.sign(y));
  }
  const rest = leanAt(0, 0);
  assert.deepEqual([...rest.matrix, ...rest.widen].map((value) => value || 0), [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0], "with no pointer it is the logo, untouched");
  assert.ok(LEAN.upright > 0 && LEAN.upright <= 0.2 && LEAN.level > 0 && LEAN.level <= LEAN.upright && LEAN.eye > 4);
  // the scene has no piece that only a tip would show: the stub's inner face and cap were drawn for the tipped view
  const scene = readFileSync("components/site/tribar.tsx", "utf8");
  assert.doesNotMatch(scene, /stubInside|\bcap\b/);
  assert.match(scene, /lens\[3\] = -lean\.widen\[0\];\s+lens\[7\] = -lean\.widen\[1\];/);
});

test("the triangle is one piece of cloth: each beam runs its whole length through the corner, and the cloth is laid by place", () => {
  const scene = readFileSync("components/site/tribar.tsx", "utf8");
  const length = Number(/^const L = ([\d.]+);/m.exec(scene)?.[1]);
  const width = Number(/^const W = ([\d.]+);/m.exec(scene)?.[1]);
  const tows = Number(/^const TOWS = (\d+);/m.exec(scene)?.[1]);
  const held = Number(/^export const WEAVE_TOWS = (\d+);/m.exec(readFileSync("lib/site-media.ts", "utf8"))?.[1]);
  assert.ok(length > 0 && width > 0 && tows > 0 && held > 0);
  // a beam's run from one corner to the next is a whole number of the cloth's pictures, so the cloth meets itself there
  const repeats = ((length - width) / width) * (tows / held);
  assert.ok(Math.abs(repeats - Math.round(repeats)) < 1e-9, `${repeats} pictures to a run`);
  assert.match(scene, /const shape = useMemo\(\(\) => beamShape\(L\), \[\]\)/, "every beam is the full length, into the corner");
  assert.doesNotMatch(scene, /beamShape\(RUN\)/);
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
  assert.match(sheet, /\.an-js \.an-stage \.an-headache\[data-reveal\] \{\s+grid-area: 1 \/ 1;\s+opacity: calc\(1 - var\(--away\)\);/);
  const away = (beat: number, line: number) => Math.min(1, Math.abs(beat - 2 - line));
  for (let beat = 0; beat <= BEATS.length; beat++) {
    const standing = [0, 1, 2, 3].filter((line) => away(beat, line) === 0);
    assert.deepEqual(standing, beat >= 2 ? [beat - 2] : [], `beat ${beat}`);
  }
  // off the held stage (a phone, reduced motion, no script) the four stand as a plain list
  assert.match(sheet, /\.an-problem-again,\s+\.an-problem-count \{\s+display: none;/);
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

// The lead, 2026-12-14, of the triangle drawn live: "it looks kinda cartoonish still" (ADR-0228 amendment 5), and the same
// day he rejected the studio photograph put in its place (amendment 6). The hero shows the live scene again; a picture
// stands in its place only where the address asks.

test("the hero's triangle is the scene drawn live, and a photograph the build serves itself is shown only when the address asks", () => {
  const media = readFileSync("lib/site-media.ts", "utf8");
  assert.ok(media.includes('from "@/public/assets/site/tribar-photo.webp"'));
  assert.ok(media.includes('new URL("../public/assets/site/tribar-photo.mp4", import.meta.url)'));
  for (const name of ["tribar.webp", "tribar-photo.webp", "tribar-photo.mp4"]) assert.ok(existsSync(`public/assets/site/${name}`), name);
  const stage = readFileSync("components/site/hero.tsx", "utf8");
  assert.match(stage, /useState<"photo" \| "live">\("live"\)/);
  assert.match(stage, /if \(asksPhoto\(\)\) setKind\("photo"\);\s+else if \(drawnByHardware\(\)\)/, "the scene is not fetched where the photograph is asked for");
  assert.match(stage, /get\("triangle"\) === "photo"/);
  assert.match(stage, /<LoopVideo render=\{tribarPhoto\} \/>/);
  // the loop is shown through the still's own outline: no edge of a video's ground can show on the page's
  assert.match(stage, /maskImage: `url\(\$\{tribarPhoto\.src\}\)`, WebkitMaskImage: `url\(\$\{tribarPhoto\.src\}\)`/);
  const sheet = readFileSync("app/site.css", "utf8");
  assert.match(sheet, /\.an-object\[data-kind="photo"\] \.an-object-frame \{[^}]*rotateY\(calc\(var\(--lean-x, 0\) \* -[\d.]+deg\)\) rotateX\(calc\(var\(--lean-y, 0\) \* [\d.]+deg\)\)/);
  // it leans by a few degrees at most
  const [across, down] = [/--lean-x, 0\) \* -([\d.]+)deg/.exec(sheet)?.[1], /--lean-y, 0\) \* ([\d.]+)deg/.exec(sheet)?.[1]].map(Number);
  assert.ok(across > 0 && across <= 6 && down > 0 && down <= 6);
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

// The lead's third ask (2026-12-14, ADR-0228 amendment 3): the carbon is to look like the real thing. The cloth is three
// pictures of one surface that scripts/site-weave.py bakes, and the scene lays them on the beams.

test("the triangle's cloth is three baked pictures the build serves itself, and the scene is told their scale", () => {
  const media = readFileSync("lib/site-media.ts", "utf8");
  for (const name of ["weave-tone.webp", "weave-normal.webp", "weave-grain.png"]) {
    assert.ok(media.includes(`from "@/public/assets/site/${name}"`), `${name} is imported, so the build serves it from the folder the sign-in lets through`);
    assert.ok(existsSync(`public/assets/site/${name}`), name);
  }
  const scene = readFileSync("components/site/tribar.tsx", "utf8");
  assert.doesNotMatch(scene, /["'`]\/assets\//, "the scene fetches no picture by a path of its own");
  // the pictures hold as many tows as the script drew, and the scene scales them by that number
  const baked = Number(/^TOWS = (\d+)/m.exec(readFileSync("scripts/site-weave.py", "utf8"))?.[1]);
  const told = Number(/^export const WEAVE_TOWS = (\d+);/m.exec(media)?.[1]);
  const laid = Number(/^const TOWS = (\d+);/m.exec(scene)?.[1]);
  assert.equal(told, baked);
  assert.match(scene, /repeat\.setScalar\(TOWS \/ WEAVE_TOWS\)/);
  // a 2x2 twill repeats every four tows: a whole number of repeats to a picture and to a beam's side
  assert.equal(baked % 4, 0);
  assert.equal(laid % 4, 0);
});

test("the scene is shown only once its cloth is on it, and its pace is watched from then", () => {
  const scene = readFileSync("components/site/tribar.tsx", "utf8");
  assert.match(scene, /if \(carbon\) onCloth\?\.\(\)/, "the stage is told the scene is ready by the cloth, not by the canvas");
  assert.match(scene, /\{carbon \? \(/, "and no beam is drawn bare before it");
  assert.match(scene, /\{dressed \? <Pace onSlow=\{onSlow\} \/> : null\}/);
  assert.doesNotMatch(scene, /onCreated/);
});
