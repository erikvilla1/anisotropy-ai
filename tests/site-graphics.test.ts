import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { drawsInSoftware, REST, ROUND, turnsAt } from "../lib/site-graphics";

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

// The lead's second review (2026-12-14, ADR-0228 amendment 2): the triangle stays whole and turns to show the illusion. A
// whole number of turns is the logo; anything between is the object seen from another side.

test("the hero's object rests as the logo, goes once round by itself and is the logo again, over and over", () => {
  // at rest for the whole of its rest, at the page's top
  for (const seconds of [0, 0.5, REST / 2, REST - 0.001]) assert.equal(turnsAt(seconds, 0), 0, `${seconds} s`);
  // then round, never backwards, to exactly one turn
  let last = 0;
  for (let step = 1; step <= 200; step++) {
    const turns = turnsAt(REST + (ROUND * step) / 200 - 1e-9, 0);
    assert.ok(turns >= last && turns <= 1 + 1e-9, `step ${step}: ${turns} after ${last}`);
    last = turns;
  }
  assert.ok(Math.abs(last - 1) < 1e-6, `a round ends on the logo: ${last}`);
  assert.ok(Math.abs(turnsAt(REST + ROUND / 2, 0) - 0.5) < 1e-9, "half way through a round it is seen from behind");
  // no jolt at either end of a round: the first and last twentieth of a second move it by less than a thousandth of a turn
  assert.ok(turnsAt(REST + 0.05, 0) < 0.001);
  assert.ok(1 - turnsAt(REST + ROUND - 0.05, 0) < 0.001);
  // and the next beat is the same as the first
  const beat = REST + ROUND;
  assert.equal(turnsAt(beat + 1, 0), 0);
  assert.ok(Math.abs(turnsAt(beat + REST + 2, 0) - turnsAt(REST + 2, 0)) < 1e-9);
  // long enough to be read as the logo before it moves, and slow enough to follow
  assert.ok(REST >= 2 && ROUND >= 5);
});

test("the stage's scroll takes the object once round as well, and leaves it the logo at both of the stage's ends", () => {
  assert.equal(turnsAt(0, 0), 0);
  assert.equal(turnsAt(0, 0.05), 0, "the first of the scroll moves nothing: the hero is read with the logo closed");
  assert.equal(turnsAt(0, 1), 1);
  assert.ok(Math.abs(turnsAt(0, 0.95) - 1) < 1e-9, "and it has closed again before the stage ends");
  let last = 0;
  for (let step = 0; step <= 100; step++) {
    const turns = turnsAt(0, step / 100);
    assert.ok(turns >= last, `progress ${step / 100}`);
    last = turns;
  }
  // the two add: a visitor who scrolls while it is going round sees it go on, not jump
  assert.ok(Math.abs(turnsAt(REST + ROUND / 2, 0.5) - 1) < 1e-9);
});

test("the scene turns the object as one thing: one turn for all of it, from the same clock and scroll, and nothing parts", () => {
  const scene = readFileSync("components/site/tribar.tsx", "utf8");
  assert.match(scene, /turnsAt\(clock\.current, live\.progress\)/);
  // one group holds every beam, and the frame sets that group's turn and size and nothing of a beam's own
  assert.equal((scene.match(/ref=\{turn\}/g) ?? []).length, 1);
  assert.doesNotMatch(scene, /\bLAYUP\b|\bspread\b|live\.pose/, "the plies that parted are gone");
  // for a visitor who asks for reduced motion it stands as the logo
  assert.match(scene, /const turns = still \? 0 : turnsAt\(/);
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
