import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import * as content from "../lib/site-content";
import { BEATS, beatAt, clockAfter, drawsInSoftware, frameAt, HELD, REST, ROUND, TURN, turnsAt } from "../lib/site-graphics";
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

// The lead's reviews of 2026-12-14 (ADR-0228 amendments 2 and 4): the triangle stays whole and only rotates. It turns flat
// to the screen, a third of the way round at a time, and a whole number of turns is the logo. At the hero it stands still;
// it turns once the page has gone on.

test("a turn of the hero's object is a third of the way round, slow out of rest and slow into it, and then it rests", () => {
  assert.ok(Math.abs(TURN * 3 - 2 * Math.PI) < 1e-12, "three turns are once round: the logo is the same picture every third");
  assert.equal(turnsAt(0), 0);
  // round, never backwards, to exactly one turn
  let last = 0;
  for (let step = 1; step <= 200; step++) {
    const turns = turnsAt((ROUND * step) / 200 - 1e-9);
    assert.ok(turns >= last && turns <= 1 + 1e-9, `step ${step}: ${turns} after ${last}`);
    last = turns;
  }
  assert.ok(Math.abs(last - 1) < 1e-6, `a turn ends on the logo: ${last}`);
  assert.ok(Math.abs(turnsAt(ROUND / 2) - 0.5) < 1e-9);
  // no jolt at either end: the first and last twentieth of a second move it by less than a thousandth of a turn
  assert.ok(turnsAt(0.05) < 0.001);
  assert.ok(1 - turnsAt(ROUND - 0.05) < 0.001);
  // it rests as the logo for the whole of its rest, and the next beat is the same as the first, one turn on
  for (const seconds of [ROUND, ROUND + 0.5, ROUND + REST - 0.001]) assert.equal(turnsAt(seconds), 1, `${seconds} s`);
  const beat = ROUND + REST;
  assert.equal(turnsAt(beat), 1);
  assert.ok(Math.abs(turnsAt(beat + 2) - (1 + turnsAt(2))) < 1e-9);
  // long enough to be read as the logo before it moves again, and slow enough to follow
  assert.ok(REST >= 2 && ROUND >= 5);
});

test("the object's clock stands still at the hero, runs once the page is past it, and never leaves a turn half made", () => {
  // at the hero, at rest: nothing moves, however long the page waits there
  assert.equal(clockAfter(0, 0.1, false, false), 0);
  assert.equal(clockAfter(ROUND + 1, 0.1, false, false), ROUND + 1);
  // past the hero a turn begins at once
  assert.ok(Math.abs(clockAfter(0, 0.1, true, false) - 0.1) < 1e-12);
  assert.ok(Math.abs(clockAfter(2, 0.1, true, true) - 2.1) < 1e-12);
  // the page comes back to the hero in the middle of a turn: the turn is finished, and the clock stops on its end
  let clock = 2;
  for (let frame = 0; frame < 400; frame++) clock = clockAfter(clock, 0.1, false, frame === 0);
  assert.equal(clock, ROUND);
  assert.equal(turnsAt(clock), 1, "it stopped as the logo");
  // the page goes on again from a rest: the next turn begins at once, not after what was left of the rest
  const again = clockAfter(clock, 0.1, true, false);
  assert.ok(Math.abs(again - (ROUND + REST + 0.1)) < 1e-9, String(again));
  assert.ok(turnsAt(again) > 1);
  // while the page stays past the hero the rests are kept
  assert.ok(Math.abs(clockAfter(ROUND + 1, 0.1, true, true) - (ROUND + 1.1)) < 1e-12);
});

test("the scene turns the object as one thing, about the line it is seen along, and only by its own clock", () => {
  const scene = readFileSync("components/site/tribar.tsx", "utf8");
  assert.match(scene, /clock\.current = clockAfter\(clock\.current, step, engaged, was\.current\)/);
  assert.match(scene, /const engaged = !still && live\.engaged/);
  // for a visitor who asks for reduced motion it stands as the logo
  assert.match(scene, /const turns = still \? 0 : turnsAt\(clock\.current\)/);
  // the turn is about the eye's line and nothing else: the pointer's nudge is the only tip out of the screen's plane
  assert.match(scene, /setFromAxisAngle\(EYE, -turns \* TURN\)/);
  assert.match(scene, /setFromAxisAngle\(UP, nudge\.current\.x \* [\d.]+\)/);
  assert.match(scene, /setFromAxisAngle\(SIDE, nudge\.current\.y \* [\d.]+\)/);
  assert.equal((scene.match(/turn\.current\.quaternion/g) ?? []).length, 1, "the group's turn is set in one place");
  assert.doesNotMatch(scene, /live\.progress/, "the scroll turns nothing by itself");
  // one group holds every beam, and the frame sets that group's turn and nothing of a beam's own
  assert.equal((scene.match(/ref=\{turn\}/g) ?? []).length, 1);
  assert.doesNotMatch(scene, /\bLAYUP\b|\bspread\b|live\.pose/, "the plies that parted are gone");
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
  assert.match(stage, /live\.engaged = beat > 0/, "the object turns from the first change of frame");
  assert.match(stage, /stage\.dataset\.frame = String\(frameAt\(beat\)\)/);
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
