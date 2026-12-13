/** Whether a WebGL renderer's name, as the browser gives it (WEBGL_debug_renderer_info), is one that draws in software and
 * not with the graphics hardware. The public page's live object (components/site/hero.tsx, ADR-0228 amendment 1) is kept
 * for hardware: in software it comes at two or three frames a second, and the page scrolls at that rate with it. The names
 * are the software renderers browsers ship or fall back to: Chromium's SwiftShader, Mesa's llvmpipe and softpipe, Windows'
 * Basic Render Driver and Apple's software renderer. An empty or hidden name is not taken for software. */
export function drawsInSoftware(renderer: string): boolean {
  return /swiftshader|llvmpipe|softpipe|software|basic render/i.test(renderer);
}
