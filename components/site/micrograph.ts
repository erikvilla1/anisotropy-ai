/** The hero's figure (ADR-0228): a laminate in section, drawn by a fragment shader after the team's banner, a white-on-black
 * micrograph of fibres in bands. Nothing here is a photograph or a measurement: every mark is noise shaped by the ply it
 * lies in. Eight plies, [0/+45/90/−45]s. A 0° ply is cut along its fibres and reads as long streaks; a 90° ply is cut
 * across them and reads as fibre ends; a ±45° ply is cut on the skew and reads as short dashes.
 *
 * The figure plays four beats (lib/site-content.ts, `hero.beats`), and `stage` says where it is: the whole part is the beat
 * and the fraction how far through it.
 *   0 Inspect  a scan line crosses the strip and the delamination between plies 3 and 4 lights as it passes
 *   1 Analyze  fringes of stress stand round the two crack fronts
 *   2 Repair   the damage is cut out in steps, a ledge per ply, and the patch is laid back in, deepest ply first
 *   3 Prove    the repaired laminate is scanned again and nothing lights
 * The geometry of the crack and of the stepped cutout is stated once, below, in shares of the strip's width and height, so
 * the callouts the page lays over the canvas (components/site/hero.tsx) point at the same places. */

/** The plies from the top face down, in degrees. */
export const PLIES: readonly number[] = [0, 45, 90, -45, -45, 90, 45, 0];
/** The delamination: along the interface under ply 3 from A to B, down through ply 4 at B, then along the interface under
 * ply 4 to C. Shares of the strip's width. */
export const CRACK = { a: 0.405, b: 0.505, c: 0.615 } as const;
/** The stepped cutout: at the top ply it runs from `left` to `right`, and each ply below is `step` narrower at each side. It is
 * `depth` plies deep. */
export const CUTOUT = { left: 0.25, right: 0.77, step: 0.03, depth: 5 } as const;

const VERTEX = `attribute vec2 p; void main() { gl_Position = vec4(p, 0.0, 1.0); }`;

const FRAGMENT = `
precision highp float;
uniform vec2 u_res;
uniform float u_time;
uniform float u_stage;
uniform float u_probe;   // the pointer's place across the strip, or -1
uniform float u_plies[8];

const float N = 8.0;
const vec3 GREEN = vec3(0.220, 0.784, 0.502);
const vec3 BLUE = vec3(0.169, 0.486, 0.753);

float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

// One ply's texture at q (x along the strip and y through the ply, both in ply thicknesses), for a ply at angle a.
float ply(vec2 q, float a, float seed) {
  float s = abs(a);
  float t = 0.0;
  if (s < 1.0) {
    // cut along the fibres: long unbroken streaks
    float n = noise(vec2(q.x * 0.16 + seed, q.y * 30.0 + seed * 7.0));
    float m = noise(vec2(q.x * 1.1 - seed, q.y * 64.0));
    t = smoothstep(0.4, 0.74, n * 0.74 + m * 0.4);
  } else if (s > 80.0) {
    // cut across the fibres: their ends, packed
    vec2 g = q * vec2(19.0, 19.0);
    vec2 c = floor(g);
    vec2 f = fract(g) - 0.5 - (vec2(hash(c + seed), hash(c - seed)) - 0.5) * 0.5;
    float r = 0.2 + 0.18 * hash(c * 1.7 + seed);
    t = smoothstep(r, r - 0.14, length(f)) * (0.3 + 0.7 * hash(c + 9.1));
    t *= 0.5;
  } else {
    // cut on the skew: short dashes, leaning with the ply's sign
    vec2 r = vec2(q.x + sign(a) * q.y * 0.9, q.y);
    float n = noise(vec2(r.x * 4.6 + seed * 3.0, r.y * 15.0 - seed));
    float m = noise(vec2(r.x * 13.0, r.y * 34.0 + seed));
    t = smoothstep(0.55, 0.82, n * 0.72 + m * 0.4) * 0.74;
  }
  return t;
}

// The delamination's line at u, as a height (0 top, 1 bottom), and whether u is on it.
float crackV(float u) {
  float wob = (noise(vec2(u * 140.0, 3.0)) - 0.5) * 0.012 + (noise(vec2(u * 34.0, 8.0)) - 0.5) * 0.014;
  float down = smoothstep(%0%, %1%, u);
  return (3.0 + down) / N + wob;
}

// How many plies deep the cutout is at u: 0 outside, up to its depth in the middle.
float cutDepth(float u) {
  float edge = min(u - %2%, %3% - u);
  return clamp(floor(edge / %4%) + 1.0, 0.0, %5%);
}

void main() {
  vec2 uv = gl_FragCoord.xy / u_res;
  float u = uv.x;
  float v = 1.0 - uv.y;
  float aspect = u_res.x / u_res.y;
  float beat = floor(u_stage);
  float t = fract(u_stage);

  // a torn line of the picture now and then, as a worn tape has
  float tear = step(0.985, hash(vec2(floor(u_time * 9.0), floor(v * 46.0))));
  u += tear * (hash(vec2(floor(u_time * 9.0), 4.0)) - 0.5) * 0.02;

  float index = min(floor(v * N), N - 1.0);
  float within = fract(v * N);
  float angle = 0.0;
  for (int k = 0; k < 8; k++) if (float(k) == index) angle = u_plies[k];
  vec2 q = vec2(u * aspect * N, within);
  float lum = ply(q, angle, index * 3.7 + 1.0);

  // a resin line between plies, and the faces of the laminate
  float seam = smoothstep(0.0, 0.09, within) * smoothstep(1.0, 0.91, within);
  lum *= mix(0.0, 1.0, seam);
  // no two plies are as bright: the laminate reads as bands, as the team's banner does
  lum *= 0.62 + 0.38 * hash(vec2(index * 5.3, 2.0));
  lum *= smoothstep(0.0, 0.012, v) * smoothstep(1.0, 0.988, v);

  // the repair: how much of the cutout is open, and how much of the patch is back
  float cut = 0.0, patch = 0.0;
  if (beat == 2.0) { cut = smoothstep(0.04, 0.42, t); patch = smoothstep(0.5, 0.96, t); }
  if (beat == 3.0) { cut = 1.0; patch = 1.0; }
  float healed = beat == 3.0 ? 1.0 - smoothstep(0.9, 1.0, t) : 1.0; // the last beat lets go of the repair before the loop starts again
  cut *= healed; patch *= healed;
  float depth = cutDepth(u);
  float inCut = step(index + 0.5, depth);
  // plies come out from the top down, and go back from the bottom up
  float out_ = inCut * step(index + 0.001, cut * %5%);
  float back = inCut * step(%5% - index - 0.999, patch * %5%);

  // the crack: a dark opening under a bright edge, gone where the repair has taken it
  float cu = clamp(u, %6%, %7%);
  float cv = crackV(cu);
  float onCrack = step(%6%, u) * step(u, %7%);
  float taper = smoothstep(%6%, %6% + 0.03, u) * smoothstep(%7%, %7% - 0.03, u);
  float dv = (v - cv) * u_res.y;
  float opening = onCrack * smoothstep(7.0 * taper + 1.0, 1.0, dv) * step(0.0, dv) * taper;
  float edge = onCrack * smoothstep(1.6, 0.2, abs(dv)) * taper;
  float crackOn = 1.0 - max(out_, back);
  lum = mix(lum, 0.0, opening * crackOn);
  lum = max(lum, edge * crackOn);

  // the cutout, open: black, with the ledges faintly lit
  float cavity = out_ * (1.0 - back);
  lum *= 1.0 - cavity * 0.94;

  vec3 col = vec3(lum);
  // the patch: new plies, a shade cooler than the parent, the adhesive a green line along the steps
  float patchTint = back * (beat == 3.0 ? mix(0.5, 0.16, smoothstep(0.0, 0.7, t)) : 0.5);
  col = mix(col, col * mix(vec3(1.0), GREEN * 1.5, 0.75), patchTint);
  float dEdge = min(abs(u - (%2% + index * %4%)), abs(u - (%3% - index * %4%))) * u_res.x;
  float wall = smoothstep(1.8, 0.4, dEdge) * step(index + 0.5, %5%) * step(%2% + index * %4% - 0.002, u) * step(u, %3% - index * %4% + 0.002);
  float floorLine = smoothstep(1.8, 0.4, within * u_res.y / N) * step(0.5, depth) * step(depth - 0.5, index) * step(index - 0.5, depth);
  float steps = max(wall * out_, floorLine * step(depth - 0.001, cut * %5%));
  float stepsLit = steps * (beat == 2.0 ? 1.0 : mix(1.0, 0.35, smoothstep(0.0, 0.7, t)));
  col = mix(col, GREEN, clamp(stepsLit, 0.0, 1.0) * 0.95);

  // the fringes of stress round the crack fronts
  if (beat == 1.0) {
    float on = smoothstep(0.0, 0.18, t) * (1.0 - smoothstep(0.86, 1.0, t));
    float field = 0.0;
    for (int k = 0; k < 2; k++) {
      vec2 tip = k == 0 ? vec2(%6%, 3.0 / N) : vec2(%7%, 4.0 / N);
      vec2 d = vec2((u - tip.x) * aspect, v - tip.y);
      float r = length(d) + 0.004;
      field += abs(d.y) / pow(r, 1.5) * 0.4;
    }
    float grow = mix(0.35, 1.0, smoothstep(0.0, 0.6, t));
    float f = field * grow;
    float band = 0.5 + 0.5 * cos(f * 6.2832 * 2.2 - u_time * 1.1);
    float mask = smoothstep(0.62, 1.15, f) * on;
    vec3 fringe = mix(BLUE, GREEN, smoothstep(0.8, 2.4, f));
    col = mix(col, col * 0.25 + fringe * (0.2 + 0.8 * pow(band, 3.0)), mask * 0.9);
  }

  // the scan line of the first and the last beat, and the probe under the pointer
  float scan = -1.0;
  if (beat == 0.0) scan = mix(-0.05, 1.05, smoothstep(0.06, 0.94, t));
  if (beat == 3.0) scan = mix(-0.05, 1.05, smoothstep(0.1, 0.8, t));
  if (u_probe >= 0.0) scan = u_probe;
  if (scan > -0.5) {
    float dx = (uv.x - scan) * u_res.x;
    float line = smoothstep(1.4, 0.0, abs(dx));
    float wake = smoothstep(-150.0, 0.0, dx) * step(dx, 0.0) * 0.16;
    col += GREEN * (line * 0.95 + wake * lum);
    // what the scan finds: the crack lights behind the line, on the first beat only
    if (beat == 0.0 && u_probe < 0.0) {
      float found = step(uv.x, scan) * (1.0 - smoothstep(0.82, 1.0, t));
      col = mix(col, GREEN * 1.25, edge * found);
      col += GREEN * 0.5 * found * onCrack * smoothstep(14.0, 0.0, abs(dv)) * taper;
    }
  }
  if (beat != 0.0 && beat != 2.0 && beat != 3.0) {
    col = mix(col, mix(GREEN, vec3(1.0), 0.3), edge * crackOn * 0.6);
  }

  // grain that is somewhere else in every picture, and the strip's ends falling away into the sheet
  float grain = hash(gl_FragCoord.xy + floor(u_time * 24.0) * 7.13);
  col *= 0.9 + 0.22 * grain;
  col += (grain - 0.5) * 0.035;
  float ends = smoothstep(0.0, 0.07, uv.x) * smoothstep(1.0, 0.93, uv.x);
  col *= mix(0.25, 1.0, ends);
  gl_FragColor = vec4(max(col, 0.0), 1.0);
}`;

/** The numbers the shader's text is filled with, in the order of its `%n%` marks. */
const fill = (source: string): string => {
  const f = (n: number) => n.toFixed(4);
  const values = [f(CRACK.b - 0.008), f(CRACK.b + 0.008), f(CUTOUT.left), f(CUTOUT.right), f(CUTOUT.step), f(CUTOUT.depth), f(CRACK.a), f(CRACK.c)];
  return source.replace(/%(\d)%/g, (_, n: string) => values[Number(n)]);
};

export type Micrograph = {
  /** Draws one picture: `time` in seconds, `stage` the beat and how far through it, `probe` the pointer's share of the width or -1. */
  draw(time: number, stage: number, probe: number): void;
  resize(): void;
  dispose(): void;
};

/** Sets the shader up on a canvas, or answers null where WebGL is not to be had (the page then shows plain bands). */
export function createMicrograph(canvas: HTMLCanvasElement): Micrograph | null {
  const gl = canvas.getContext("webgl", { antialias: false, alpha: false, powerPreference: "low-power" });
  if (!gl) return null;
  const compile = (type: number, source: string) => {
    const shader = gl.createShader(type);
    if (!shader) return null;
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
      console.warn("micrograph shader:", gl.getShaderInfoLog(shader));
      gl.deleteShader(shader);
      return null;
    }
    return shader;
  };
  const vertex = compile(gl.VERTEX_SHADER, VERTEX);
  const fragment = compile(gl.FRAGMENT_SHADER, fill(FRAGMENT));
  const program = gl.createProgram();
  if (!vertex || !fragment || !program) return null;
  gl.attachShader(program, vertex);
  gl.attachShader(program, fragment);
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    console.warn("micrograph program:", gl.getProgramInfoLog(program));
    return null;
  }
  gl.useProgram(program);
  const buffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  const place = gl.getAttribLocation(program, "p");
  gl.enableVertexAttribArray(place);
  gl.vertexAttribPointer(place, 2, gl.FLOAT, false, 0, 0);
  const uniform = (name: string) => gl.getUniformLocation(program, name);
  const res = uniform("u_res"), time = uniform("u_time"), stage = uniform("u_stage"), probe = uniform("u_probe");
  gl.uniform1fv(uniform("u_plies"), new Float32Array(PLIES));

  const resize = () => {
    // Sharp on a dense screen, but never more than one and a half device pixels a pixel: the picture is noise.
    const unit = Math.min(1.5, window.devicePixelRatio || 1);
    const width = Math.max(1, Math.round(canvas.clientWidth * unit));
    const height = Math.max(1, Math.round(canvas.clientHeight * unit));
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    gl.viewport(0, 0, width, height);
    gl.uniform2f(res, width, height);
  };
  resize();
  return {
    draw(seconds, at, pointer) {
      gl.uniform1f(time, seconds);
      gl.uniform1f(stage, at);
      gl.uniform1f(probe, pointer);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    },
    resize,
    // The context is the canvas's and is left alive: a canvas hands the same one out again, and a lost one compiles nothing.
    dispose() {
      gl.deleteProgram(program);
      gl.deleteShader(vertex);
      gl.deleteShader(fragment);
      gl.deleteBuffer(buffer);
    },
  };
}
