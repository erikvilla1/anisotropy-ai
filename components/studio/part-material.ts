import * as THREE from "three";

/**
 * The two materials an engineering model is drawn with (ADR-0063 amendment 6), beside the results material of a coupon (`field-material.ts`):
 *
 * - `outsideMaterial`: a part's outside in one plain colour, under a light that sits a little up and to the left of the viewer, so each face
 *   keeps one even tone. What is in front of the cut is left out.
 * - `cutMaterial`: a part's own face on the cut. Where it is solved each element is one flat colour, exactly the legend's: no light, no tone
 *   mapping and no blending with its neighbour's. The mesh's lines are thin, and fade out where elements are too small to tell apart.
 *
 * Both write the screen's own colours, so nothing after them may change one. Edges are lines of their own (`edge-lines.tsx`).
 */

/** The twelve bands the shader holds; a shorter scale repeats its last. */
const BANDS = 12;

/** The plain colours, for a light ground and a dark one alike: the body a repair or a joint is made on, what is bonded to it, a cover, the
 * adhesive and a resin; and the quieter tones a part takes beside a result, so that only a solved value is in colour. */
export const PART_COLORS = { body: "#b8bec7", bonded: "#6f9bc8", cover: "#8fb4d9", adhesive: "#e2a83b", resin: "#cbb68c" } as const;
export const QUIET_COLORS = { body: "#ccd0d6", bonded: "#ccd0d6", cover: "#ccd0d6", adhesive: "#b3b0a8", resin: "#c4bfb0" } as const;
export type PartTone = keyof typeof PART_COLORS;
export const EDGE_COLOR = "#12151a";
const PICKED = "vec3(0.36, 0.60, 0.95)";

const rgb = (hex: string) => new THREE.Vector3(...([1, 3, 5].map((k) => parseInt(hex.slice(k, k + 2), 16) / 255) as [number, number, number]));

const OUTSIDE_VERTEX = /* glsl */ `
  varying vec3 vAt; varying vec3 vFacing; varying vec3 vOwn;
  #ifdef USE_COLOR
    varying vec3 vPaint;
  #endif
  void main() {
    #ifdef USE_COLOR
      vPaint = color;
    #endif
    vec4 world = modelMatrix * vec4(position, 1.0);
    vAt = world.xyz; vOwn = normal; vFacing = normalMatrix * normal;
    gl_Position = projectionMatrix * viewMatrix * world;
  }`;
const OUTSIDE_FRAGMENT = /* glsl */ `
  uniform vec3 uPlain; uniform float uCut, uPicked, uDim, uEven, uOpacity;
  varying vec3 vAt; varying vec3 vFacing; varying vec3 vOwn;
  #ifdef USE_COLOR
    varying vec3 vPaint;
  #endif
  void main() {
    if (vAt.y < uCut) discard;
    #ifdef USE_COLOR
      if (uEven > 0.5) { gl_FragColor = vec4(mix(vPaint, vec3(1.0), 0.3 * uPicked), uOpacity); return; } // a result's colour, as the legend has it
      vec3 own = vPaint;
    #else
      vec3 own = uPlain;
    #endif
    vec3 n = normalize(gl_FrontFacing ? vFacing : -vFacing);
    float lit = 0.74 + 0.20 * max(dot(n, normalize(vec3(-0.30, 0.35, 1.0))), 0.0) + 0.10 * max(normalize(vOwn).z, 0.0);
    vec3 c = mix(own, ${PICKED}, 0.8 * uPicked);
    c = mix(c, vec3(0.885, 0.90, 0.92), 0.78 * uDim);
    gl_FragColor = vec4(min(c * lit, 1.0), uOpacity);
  }`;

const CUT_VERTEX = /* glsl */ `
  attribute float value; attribute vec2 cell;
  flat varying float vValue; varying vec2 vCell;
  void main() { vValue = value; vCell = cell; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
const CUT_FRAGMENT = /* glsl */ `
  uniform vec3 uPlain; uniform vec3 uBands[${BANDS}]; uniform float uCount, uLow, uHigh, uMesh, uPicked, uDim, uPixel, uShow;
  flat varying float vValue; varying vec2 vCell;
  void main() {
    vec3 c = mix(uPlain, ${PICKED}, 0.8 * uPicked);
    c = mix(c, vec3(0.885, 0.90, 0.92), 0.78 * uDim);
    if (vValue > -1.0e29) {
      int band = int(clamp(floor(uCount * (vValue - uLow) / max(uHigh - uLow, 1.0e-30)), 0.0, uCount - 1.0));
      vec3 own = c;
      for (int i = 0; i < ${BANDS}; i++) if (i == band) c = uBands[i];
      c = mix(c, mix(c, vec3(0.93), 0.82), uDim);
      if (uShow < 1.0) c = mix(own, c, uShow); // the colours come in as the parts' own go
    }
    if (uMesh > 0.0 && vCell.x >= 0.0) {
      vec2 px = fwidth(vCell) + 1.0e-9;                       // how much of an element one pixel is, each way
      vec2 seen = smoothstep(vec2(4.0), vec2(9.0), 1.0 / px); // no line where an element is a few pixels
      vec2 off = min(vCell, 1.0 - vCell) / px;
      vec2 line = (1.0 - smoothstep(vec2(0.1), vec2(0.9), off / uPixel)) * seen;
      c = mix(c, vec3(0.07, 0.08, 0.10), 0.55 * uMesh * max(line.x, line.y));
    }
    gl_FragColor = vec4(c, 1.0);
  }`;

// a face stands a hair behind its own edges, so an edge is whole and not broken by the face it bounds
const BEHIND = { polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 } as const;

/** `painted` takes each corner's own colour (its `color` attribute, as the screen's) in place of one for the part. */
export function outsideMaterial(painted = false): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({ vertexColors: painted, vertexShader: OUTSIDE_VERTEX, fragmentShader: OUTSIDE_FRAGMENT, side: THREE.DoubleSide, toneMapped: false, ...BEHIND,
    uniforms: { uPlain: { value: rgb(PART_COLORS.body) }, uCut: { value: -1e9 }, uPicked: { value: 0 }, uDim: { value: 0 }, uEven: { value: 0 }, uOpacity: { value: 1 } } });
}
export function cutMaterial(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({ vertexShader: CUT_VERTEX, fragmentShader: CUT_FRAGMENT, side: THREE.DoubleSide, toneMapped: false, ...BEHIND,
    uniforms: { uPlain: { value: rgb(PART_COLORS.body) }, uPicked: { value: 0 }, uDim: { value: 0 }, uLow: { value: 0 }, uHigh: { value: 1 }, uCount: { value: BANDS }, uMesh: { value: 0 },
      uPixel: { value: 1 }, uShow: { value: 1 }, uBands: { value: Array.from({ length: BANDS }, () => new THREE.Vector3()) } } });
}

/** A part's plain colour, how much of the picked colour it takes, 0 to 1, and whether it is one of the others beside what is picked. */
export function setPlain(material: THREE.ShaderMaterial, hex: string, picked: number, dim: boolean): void {
  material.uniforms.uPlain.value = rgb(hex); material.uniforms.uPicked.value = picked; material.uniforms.uDim.value = dim ? 1 : 0;
}
/** A part's colour on its way from its own, `share` 0, to the quiet tone it takes beside a result, 1. */
export function setTone(material: THREE.ShaderMaterial, own: string, quiet: string, share: number): void {
  (material.uniforms.uPlain.value as THREE.Vector3).copy(rgb(own)).lerp(rgb(quiet), share);
}
/** The scale a cut face reads its colours from, the lowest band first. */
export function setBands(material: THREE.ShaderMaterial, colors: readonly string[], low: number, high: number): void {
  const at = material.uniforms.uBands.value as THREE.Vector3[];
  at.forEach((v, i) => v.copy(rgb(colors[Math.min(i, colors.length - 1)])));
  material.uniforms.uCount.value = Math.min(BANDS, colors.length); material.uniforms.uLow.value = low; material.uniforms.uHigh.value = high;
}

/** The colours of what is drawn over a model, on the light ground and the dark one: what holds it, its load, the faces bonded, the model as it
 * was under a change, a size being dragged, and what is picked. */
export const OVER_COLORS = {
  light: { held: "#0b7285", load: "#c2370b", bond: "#c2188f", was: "#5b6672", moved: "#1d4ed8", picked: "#1d4ed8", ring: "#14181d" },
  dark: { held: "#38c6d9", load: "#f5a524", bond: "#ff4fd8", was: "#a3abb6", moved: "#8ab4ff", picked: "#8ab4ff", ring: "#f4f4f5" },
} as const;
