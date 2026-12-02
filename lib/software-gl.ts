/** Whether WebGL is drawn on the processor rather than a graphics card (ADR-0063 amendment 5). Chrome's SwiftShader does it on a computer
 * with no graphics card or with its card blocked, in a remote desktop, and on the machines that run the browser tests; Mesa's llvmpipe and
 * softpipe and Windows's basic render driver do it elsewhere. There the presentation room's environment map takes seconds to make, and the
 * page stands still while it is made. Pure: `tests/software-gl.test.ts` runs it in Node. */

const SOFTWARE = /swiftshader|llvmpipe|softpipe|basic render driver|software rasterizer/i;

/** Whether a WebGL renderer's name is one that draws in software. An empty name (a browser that keeps it to itself) is taken as a card. */
export const drawnInSoftware = (renderer: string): boolean => SOFTWARE.test(renderer);

type NamedContext = Pick<WebGLRenderingContext, "getExtension" | "getParameter" | "RENDERER">;

/** The name a WebGL context gives its renderer, or "" when the browser keeps it to itself. */
export function rendererName(gl: NamedContext): string {
  try {
    const info = gl.getExtension("WEBGL_debug_renderer_info") as { UNMASKED_RENDERER_WEBGL: number } | null;
    const name = gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER);
    return typeof name === "string" ? name : "";
  } catch {
    return "";
  }
}
