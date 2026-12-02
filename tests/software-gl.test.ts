import { test } from "node:test";
import assert from "node:assert/strict";
import { drawnInSoftware, rendererName } from "../lib/software-gl";

// ADR-0063 amendment 5: where WebGL is drawn on the processor, the presentation room is plain lights, not an environment map

test("a renderer that draws on the processor is told from a graphics card by its name", () => {
  for (const software of [
    "ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)", // the browser tests' machines, and this one
    "Google SwiftShader",
    "llvmpipe (LLVM 15.0.7, 256 bits)",
    "ANGLE (Microsoft, Microsoft Basic Render Driver Direct3D11 vs_5_0 ps_5_0, D3D11)",
  ]) assert.equal(drawnInSoftware(software), true, software);
  for (const card of [
    "ANGLE (Intel, Intel(R) UHD Graphics 620 Direct3D11 vs_5_0 ps_5_0, D3D11)",
    "ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 Laptop GPU Direct3D11 vs_5_0 ps_5_0, D3D11)",
    "Apple M2",
    "Mali-G78",
    "", // a browser that keeps the name to itself: taken as a card, so the room is drawn as decided
  ]) assert.equal(drawnInSoftware(card), false, card);
});

test("the renderer's name is read from the context, unmasked where the browser gives it", () => {
  const UNMASKED = 0x9246;
  const context = (named: Record<number, unknown>, extension: boolean) => ({
    RENDERER: 0x1f01,
    getExtension: (name: string) => (extension && name === "WEBGL_debug_renderer_info" ? { UNMASKED_RENDERER_WEBGL: UNMASKED } : null),
    getParameter: (p: number) => named[p],
  }) as unknown as Parameters<typeof rendererName>[0];
  assert.equal(rendererName(context({ [UNMASKED]: "llvmpipe (LLVM 15.0.7, 256 bits)", 0x1f01: "WebKit WebGL" }, true)), "llvmpipe (LLVM 15.0.7, 256 bits)");
  assert.equal(rendererName(context({ 0x1f01: "Mali-G78" }, false)), "Mali-G78", "no extension: the plain name");
  assert.equal(rendererName(context({}, true)), "");
  const throws = { RENDERER: 0x1f01, getExtension: () => { throw new Error("context lost"); }, getParameter: () => null } as unknown as Parameters<typeof rendererName>[0];
  assert.equal(rendererName(throws), "");
});
