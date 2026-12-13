import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { drawsInSoftware } from "../lib/site-graphics";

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
