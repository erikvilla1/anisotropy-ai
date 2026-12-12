"use client";

import { forwardRef, memo, useEffect, useImperativeHandle, useRef, type CSSProperties, type ReactNode } from "react";
import "./figures.css";
import "./step-patch-sequence.css";

/** What the repair section tells its figure as the page scrolls: how far through the whole repair it is, from 0 to 1. */
export type SequenceHandle = { set(progress: number): void };

/* ---------- the drawing's measures, in its own units (the view box is 1600 by 1050) ---------- */

const W = 1600;
const H = 1050;
const CX = 800;
/** A ply's thickness as drawn, and the laminate's top face. A section's thickness is always drawn larger than life. */
const T = 44;
const TOP = 422;
/** The layup, top ply first: [0/+45/90/−45]s, the page's own. */
const ANGLES = [0, 45, 90, -45, -45, 90, 45, 0] as const;
const BOTTOM = TOP + ANGLES.length * T;
const X0 = 170;
const X1 = 1430;
/** The repair: the top four plies come out, the deepest cut the narrowest, each ply above it one step length wider. */
const CUT = 4;
const DEEP = 140;
const STEP = 75;
const half = (ply: number) => DEEP + (CUT - 1 - ply) * STEP;
const yOf = (ply: number) => TOP + ply * T;
const COVER = half(0) + 55;
const COVER_T = 20;
/** The plot of step five: bondline shear along the bond, with the allowable as its top line. */
const PLOT = { left: CX - half(0) - 70, right: CX + half(0) + 70, base: TOP - 80, allow: TOP - 296 };
/** The plan view in the corner: the same repair from above, at this share of the section's scale. */
const PLAN = { x: 1385, y: 922, scale: 0.3, squash: 0.62 };

const angleLabel = (angle: number) => `${angle === 45 ? "+" : angle < 0 ? "−" : ""}${Math.abs(angle)}°`;
/** A number as a path writes it, to a tenth, so the server and the browser write the same figure. */
const n = (value: number) => String(Math.round(value * 10) / 10);
/** A fixed scatter: the same number for the same seed in every engine, which `Math.sin` tricks do not promise. */
function scatter(seed: number) {
  let h = Math.imul(seed ^ 0x9e3779b9, 0x85ebca6b);
  h ^= h >>> 13;
  h = Math.imul(h, 0xc2b2ae35);
  h ^= h >>> 16;
  return (h >>> 0) / 4294967296;
}

/** A ply's marks between two stations, laid on one grid for the whole laminate so a piece cut out of a ply and the ply it
 * came from still line up. In section a 0° ply shows its fibres as long strokes, a 90° ply as fibre ends, and a ±45° ply as
 * strokes leaning the way the ply turns. */
function marks(ply: number, from: number, to: number) {
  const angle = ANGLES[ply];
  const y = yOf(ply);
  let d = "";
  if (angle === 0) {
    [11, 22, 33].forEach((row, r) => {
      let x = X0 - scatter(ply * 97 + r * 13 + 1) * 140;
      for (let i = 0; x < X1; i++) {
        const length = 110 + scatter(ply * 131 + r * 17 + i * 7 + 3) * 230;
        const start = Math.max(x, from);
        const end = Math.min(x + length, to);
        if (end - start > 3) d += `M${n(start)} ${n(y + row)}H${n(end)}`;
        x += length + 9 + scatter(ply * 151 + r * 19 + i * 11 + 5) * 14;
      }
    });
  } else if (angle === 90) {
    [10, 22, 34].forEach((row, r) => {
      for (let i = 0, x = X0 + 6 + (r % 2) * 6; x < X1 - 4; i++, x += 12) {
        const px = x + (scatter(ply * 211 + r * 23 + i) - 0.5) * 3;
        if (px < from || px >= to) continue;
        d += `M${n(px)} ${n(y + row + (scatter(ply * 223 + r * 29 + i) - 0.5) * 3)}h0`;
      }
    });
  } else {
    const run = 28;
    for (let x = X0 + 5; x + run < X1; x += 15) {
      // A leaning stroke that crosses a cut is trimmed at the cut.
      const start = Math.max(x, from);
      const end = Math.min(x + run, to);
      if (end - start < 1) continue;
      const lift = (at: number) => 8 + ((T - 16) * (at - x)) / run;
      d += angle > 0 ? `M${n(start)} ${n(y + T - lift(start))}L${n(end)} ${n(y + T - lift(end))}` : `M${n(start)} ${n(y + lift(start))}L${n(end)} ${n(y + lift(end))}`;
    }
  }
  return d;
}
const texture = (ply: number, repair = false) => `seq-tex${ANGLES[ply] === 90 ? " is-dots" : ""}${repair ? " is-repair" : ""}`;

/** A delamination: two faces of an interface that have parted, drawn as a thin lens between two stations. */
function lens(left: number, right: number, y: number) {
  const a = CX + left + (right - left) * 0.3;
  const b = CX + left + (right - left) * 0.7;
  return `M${CX + left} ${y}C${n(a)} ${y - 3.5} ${n(b)} ${y - 3.5} ${CX + right} ${y}C${n(b)} ${y + 3} ${n(a)} ${y + 3} ${CX + left} ${y}Z`;
}
/** A crack through a ply, as offsets from the laminate's middle. */
const crack = (...points: [number, number][]) => points.map(([dx, y], i) => `${i ? "L" : "M"}${CX + dx} ${y}`).join("");

/** The impact damage ply by ply, as a micrograph shows it under a blunt hit: a little crushing under the hit, shear cracks
 * leaning outward through each ply, and delaminations running along the interfaces between their ends, so the damage
 * widens with depth. All of it lies inside the deepest cut. */
function damage(ply: number): { cracks: string; lenses: string } {
  const a = yOf(ply);
  const b = a + T;
  if (ply === 0)
    return {
      cracks: crack([-3, a + 1], [-6, a + 10], [-2, a + 19], [-7, a + 30]) + crack([5, a + 2], [9, a + 14], [6, a + 26]) + crack([-14, a + 6], [-30, a + 30], [-38, b]) + crack([15, a + 8], [27, a + 27], [36, b]),
      lenses: lens(-46, 42, b),
    };
  if (ply === 1)
    return {
      cracks: crack([-36, a], [-48, a + 20], [-60, b]) + crack([-58, a + 6], [-72, a + 34], [-78, b]) + crack([33, a], [47, a + 24], [55, b]) + crack([52, a + 10], [66, b]),
      lenses: lens(-90, -22, b) + lens(18, 80, b),
    };
  if (ply === 2)
    return {
      cracks:
        crack([-76, a], [-88, a + 22], [-100, b]) + crack([-98, a + 10], [-112, b]) + crack([-26, a + 4], [-30, b - 4]) + crack([70, a], [84, a + 20], [92, b]) + crack([88, a + 14], [104, b]) + crack([24, a + 3], [27, b - 3]),
      lenses: lens(-126, -40, b) + lens(34, 114, b),
    };
  return {
    cracks:
      crack([-108, a], [-116, a + 18], [-112, a + 32]) + crack([-62, a + 2], [-68, a + 22]) + crack([-124, a + 4], [-128, a + 20]) + crack([100, a], [108, a + 16], [104, a + 30]) + crack([50, a + 2], [56, a + 24]) + crack([8, a + 3], [12, a + 18]),
    lenses: "",
  };
}

/** The bond's path through the section: down the steps on one side, across the floor of the cutout, up the other. */
const BOND = (() => {
  let d = `M${CX - half(0)} ${TOP}`;
  for (let ply = 0; ply < CUT; ply++) d += `V${yOf(ply + 1)}H${CX - (ply + 1 < CUT ? half(ply + 1) : -half(ply))}`;
  for (let ply = CUT - 1; ply >= 0; ply--) d += `V${yOf(ply)}${ply > 0 ? `H${CX + half(ply - 1)}` : ""}`;
  return d;
})();

/** The edges a cut leaves at one ply: the riser on each side and the ledge at its foot. */
function ledge(ply: number) {
  const a = yOf(ply);
  const b = a + T;
  if (ply === CUT - 1) return `M${CX - half(ply)} ${a}V${b}H${CX + half(ply)}V${a}`;
  return `M${CX - half(ply)} ${a}V${b}H${CX - half(ply + 1)}M${CX + half(ply)} ${a}V${b}H${CX + half(ply + 1)}`;
}

/** Bondline shear at a station, as a share of the allowable: it peaks where each step ends, highest at the ends of the bond,
 * and falls away between. The shape is the textbook one for a stepped joint in tension; no value is read off it. */
const PEAKS: readonly [number, number][] = [
  [half(0), 0.62],
  [half(1), 0.36],
  [half(2), 0.3],
  [half(3), 0.42],
];
function shear(dx: number) {
  const d = dx < 0 ? -dx : dx;
  if (d > half(0)) return 0;
  let value = d >= DEEP ? 0.1 : 0.04 + 0.06 * (d / DEEP) * (d / DEEP);
  for (const [at, height] of PEAKS) {
    const away = d > at ? d - at : at - d;
    if (away < 60) {
      const fall = 1 - away / 60;
      value += height * fall * fall * fall;
    }
  }
  return value;
}
const shearY = (dx: number) => PLOT.base - shear(dx) * (PLOT.base - PLOT.allow);
const CURVE = (() => {
  let d = `M${CX - half(0)} ${PLOT.base}`;
  for (let dx = -half(0); dx <= half(0); dx += 2.5) d += `L${n(CX + dx)} ${n(shearY(dx))}`;
  return `${d}L${CX + half(0)} ${PLOT.base}`;
})();

/** A plan-view ring: the edge of one ply's cut seen from above. */
function ring(halfWidth: number) {
  const w = halfWidth * PLAN.scale;
  const h = w * PLAN.squash;
  return { x: PLAN.x - w, y: PLAN.y - h, width: w * 2, height: h * 2, rx: h * 0.86 };
}
/** Ply lines across the plan view at a ply's angle, counted counterclockwise from the section line. */
function planHatch(angle: number) {
  const [ux, uy] = angle === 0 ? [1, 0] : angle === 90 ? [0, -1] : angle > 0 ? [0.7071, -0.7071] : [0.7071, 0.7071];
  let d = "";
  for (let k = -17; k <= 17; k++) {
    const px = PLAN.x - uy * k * 10;
    const py = PLAN.y + ux * k * 10;
    d += `M${n(px - ux * 170)} ${n(py - uy * 170)}L${n(px + ux * 170)} ${n(py + uy * 170)}`;
  }
  return d;
}

/* ---------- the play: where everything is at a moment of the repair ---------- */

const clamp = (value: number) => (value < 0 ? 0 : value > 1 ? 1 : value);
/** How far `u` is from `a` to `b`, held to 0..1. */
const span = (u: number, a: number, b: number) => clamp((u - a) / (b - a));
/** In from `a` to `b`, out from `c` to `d`. */
const band = (u: number, a: number, b: number, c: number, d: number) => Math.min(span(u, a, b), 1 - span(u, c, d));
const easeOut = (t: number) => 1 - (1 - t) * (1 - t) * (1 - t);
const easeInOut = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - ((2 - 2 * t) * (2 - 2 * t) * (2 - 2 * t)) / 2);
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

/* The clock is `u`, the repair's progress in steps: 0..1 maps the damage, 1..2 cuts the steps, 2..3 lays the patch, 3..4
 * cures and inspects, 4..5 shows it holds. */
const STILL = 5;
const firstScan = (u: number) => lerp(-470, 470, easeInOut(span(u, 0.14, 0.62)));
const secondScan = (u: number) => lerp(-450, 450, easeInOut(span(u, 3.62, 3.9)));
const cutAt = (ply: number) => 1.08 + 0.19 * ply;
const laidAt = (ply: number) => 2.2 + (CUT - 1 - ply) * 0.14;

type Pose = { o: number; x?: number; y?: number };
const TRACKS: Record<string, (u: number) => Pose> = {
  impact: (u) => ({ o: 1 - span(u, 0.1, 0.2) }),
  probe1: (u) => ({ o: band(u, 0.04, 0.12, 0.64, 0.72), x: firstScan(u) }),
  bound: (u) => ({ o: band(u, 0.62, 0.74, 1.0, 1.1) }),
  dims1: (u) => ({ o: band(u, 0.74, 0.86, 1.0, 1.08) }),
  stepDim: (u) => ({ o: band(u, 1.86, 1.95, 2.0, 2.08) }),
  bondNote: (u) => ({ o: band(u, 2.12, 2.22, 2.62, 2.7) }),
  matchNote: (u) => ({ o: band(u, 2.3, 2.4, 2.66, 2.74) }),
  cover: (u) => ({ o: span(u, 2.74, 2.8), y: -100 * (1 - easeOut(span(u, 2.74, 2.92))) }),
  coverNote: (u) => ({ o: band(u, 2.88, 2.95, 3.0, 3.06) }),
  blanket: (u) => ({ o: band(u, 3.04, 3.14, 3.5, 3.6), y: -34 * (1 - easeOut(span(u, 3.04, 3.2))) }),
  bag: (u) => ({ o: band(u, 3.1, 3.2, 3.5, 3.6), y: -46 * (1 - easeOut(span(u, 3.1, 3.28))) }),
  cureNotes: (u) => ({ o: band(u, 3.22, 3.3, 3.48, 3.56) }),
  // The heater shows it is on by breathing as the page moves through the cure.
  heat: (u) => ({ o: band(u, 3.2, 3.26, 3.5, 3.58) * (0.45 + 0.55 * Math.abs(Math.sin((u - 3.2) * Math.PI * 9))) }),
  probe2: (u) => ({ o: band(u, 3.58, 3.64, 3.9, 3.96), x: secondScan(u) }),
  verified: (u) => ({ o: band(u, 3.6, 3.64, 4.0, 4.1) }),
  cleanNote: (u) => ({ o: band(u, 3.88, 3.95, 4.0, 4.08) }),
  loadLeft: (u) => ({ o: span(u, 4.02, 4.16), x: 22 * (1 - easeOut(span(u, 4.02, 4.2))) }),
  loadRight: (u) => ({ o: span(u, 4.02, 4.16), x: -22 * (1 - easeOut(span(u, 4.02, 4.2))) }),
  axes: (u) => ({ o: span(u, 4.06, 4.18) }),
  allow: (u) => ({ o: span(u, 4.14, 4.26) }),
  drops: (u) => ({ o: span(u, 4.16, 4.32) }),
  margin: (u) => ({ o: span(u, 4.74, 4.86) }),
  planImpact: (u) => ({ o: 1 - span(u, 1.08, 1.2) }),
  planDamage: (u) => ({ o: band(u, 0.36, 0.46, 1.08, 1.2) }),
  planCover: (u) => ({ o: span(u, 2.74, 2.9) }),
  planScan: (u) => ({ o: Math.max(band(u, 0.04, 0.12, 0.64, 0.72), band(u, 3.58, 3.64, 3.9, 3.96)), x: (u < 2 ? firstScan(u) : secondScan(u)) * PLAN.scale }),
  planLoad: (u) => ({ o: span(u, 4.02, 4.16) }),
};
for (let ply = 0; ply < CUT; ply++) {
  const cut = cutAt(ply);
  const laid = laidAt(ply);
  // A damaged ply is scribed, then lifts out of the laminate and is gone.
  TRACKS[`plug${ply}`] = (u) => ({ o: 1 - span(u, cut + 0.12, cut + 0.24), y: -(ply * T + 90) * easeInOut(span(u, cut + 0.03, cut + 0.24)) });
  TRACKS[`ledge${ply}`] = (u) => ({ o: Math.min(span(u, cut, cut + 0.05), 1 - span(u, 2.05, 2.25)) });
  // A repair ply comes down from above the surface and seats on its step.
  TRACKS[`patch${ply}`] = (u) => ({ o: span(u, laid, laid + 0.07), y: -(ply * T + 110) * (1 - easeOut(span(u, laid, laid + 0.2))) });
  TRACKS[`planRing${ply}`] = (u) => ({ o: span(u, cut, cut + 0.1) });
  TRACKS[`planPly${ply}`] = (u) => ({ o: span(u, laid, laid + 0.14) });
}

/** The windows that uncover a drawing as something passes over it: each is a clip rectangle's left edge and width. */
type Window = { x: number; w: number };
const WINDOWS: Record<string, (u: number) => Window> = {
  // The first scan uncovers the damage behind the probe.
  reveal: (u) => ({ x: 0, w: u >= 0.62 ? W : CX + firstScan(u) }),
  // The adhesive goes down from the floor of the cutout outward.
  bond: (u) => {
    const w = (half(0) + 30) * easeInOut(span(u, 2.02, 2.24));
    return { x: CX - w, w: w * 2 };
  },
  // The second scan leaves the bond marked as read behind it.
  verify: (u) => ({ x: CX - 470, w: Math.max(0, secondScan(u) + 470) }),
  // The plot is drawn from left to right.
  curve: (u) => ({ x: PLOT.left - 10, w: (PLOT.right - PLOT.left + 20) * easeInOut(span(u, 4.22, 4.72)) }),
};

const shown = (o: number) => (o <= 0.002 ? 0 : o >= 0.998 ? 1 : Math.round(o * 1000) / 1000);
function poseStyle(pose: Pose): CSSProperties {
  const o = shown(pose.o);
  const style: CSSProperties = { opacity: o };
  if (o === 0) style.visibility = "hidden";
  if (pose.x !== undefined || pose.y !== undefined) style.transform = `translate(${n(pose.x ?? 0)}px, ${n(pose.y ?? 0)}px)`;
  return style;
}

/* ---------- small marks used more than once ---------- */

/** The tick a dimension line ends in. */
const tick = (x: number, y: number) => `M${x - 5} ${y + 5}L${x + 5} ${y - 5}`;
/** An arrow from one point to another, its head at the second. */
function arrow(x1: number, y1: number, x2: number, y2: number, head = 12) {
  const length = Math.sqrt((x2 - x1) * (x2 - x1) + (y2 - y1) * (y2 - y1));
  const ux = (x2 - x1) / length;
  const uy = (y2 - y1) / length;
  const bx = x2 - ux * head;
  const by = y2 - uy * head;
  return `M${n(x1)} ${n(y1)}L${n(x2)} ${n(y2)}M${n(bx - uy * head * 0.5)} ${n(by + ux * head * 0.5)}L${n(x2)} ${n(y2)}L${n(bx + uy * head * 0.5)} ${n(by - ux * head * 0.5)}`;
}

/** The inspection probe at the laminate's middle, standing on a surface `rise` above the top face; its track moves it. Its
 * beam runs through the thickness under it. */
function Probe({ rise = 0, label }: { rise?: number; label: string }) {
  const foot = TOP - rise;
  return (
    <g>
      <line className="fig-accent" x1={CX} y1={foot} x2={CX} y2={BOTTOM} />
      <path className="fig-thin" d={`M${CX} ${foot - 46}C${CX} ${foot - 92} ${CX + 40} ${foot - 84} ${CX + 44} ${foot - 132}`} />
      <rect className="fig-solid" x={CX - 28} y={foot - 46} width="56" height="38" />
      <rect className="fig-line" x={CX - 28} y={foot - 46} width="56" height="38" />
      <rect className="fig-solid" x={CX - 20} y={foot - 8} width="40" height="8" />
      <rect className="fig-line" x={CX - 20} y={foot - 8} width="40" height="8" />
      <text className="fig-label is-accent seq-end seq-central" x={CX - 42} y={foot - 27}>
        {label}
      </text>
    </g>
  );
}

/* ---------- the figure ---------- */

/** A step-patch repair in section, played by the page's scroll (ADR-0228). The drawing is one cut through an eight-ply
 * laminate, and the repair section moves it through five steps: the scan that finds the damage under an impact and sets its
 * boundary; the damaged plies cut out one at a time, each cut a step wider than the one below; repair plies laid back at
 * the parent's angles over an adhesive film, and a cover ply; the cure under a vacuum bag and heat blanket, and a second
 * scan of the bond; the repaired laminate pulled in tension, with the shear along its bond plotted under the allowable.
 * A plan view in the corner follows the same steps from above, with the section line the drawing is cut on.
 *
 * The page calls `set` on every picture while it scrolls, so nothing here is React state: every moving part is an element
 * kept by name, and `set` writes its opacity and place, or a clip rectangle's width, straight to it. As rendered, before any
 * call, the figure is the finished repair with its plot, which is also what a visitor who asks for reduced motion sees. */
export const StepPatchSequence = memo(
  forwardRef<SequenceHandle>(function StepPatchSequence(_, ref) {
    const root = useRef<SVGSVGElement>(null);
    const parts = useRef<Record<string, SVGElement | null>>({});
    const clips = useRef<Record<string, SVGRectElement | null>>({});
    const last = useRef<{ u: number; written: Record<string, string> }>({ u: STILL, written: {} });

    useImperativeHandle(
      ref,
      () => ({
        set(progress: number) {
          const u = clamp(progress) * STILL;
          const state = last.current;
          if (u === state.u) return;
          state.u = u;
          for (const key in TRACKS) {
            const element = parts.current[key];
            if (!element) continue;
            const pose = TRACKS[key](u);
            const o = shown(pose.o);
            const place = pose.x !== undefined || pose.y !== undefined ? `translate(${n(pose.x ?? 0)}px, ${n(pose.y ?? 0)}px)` : "";
            const text = `${o}|${place}`;
            if (state.written[key] === text) continue;
            state.written[key] = text;
            element.style.opacity = String(o);
            element.style.visibility = o === 0 ? "hidden" : "";
            if (place) element.style.transform = place;
          }
          for (const key in WINDOWS) {
            const element = clips.current[key];
            if (!element) continue;
            const { x, w } = WINDOWS[key](u);
            const text = `${n(x)}|${n(w)}`;
            if (state.written[`clip:${key}`] === text) continue;
            state.written[`clip:${key}`] = text;
            element.setAttribute("x", n(x));
            element.setAttribute("width", n(w));
          }
        },
      }),
      [],
    );

    // Labels keep one size on the screen: the figure measures how large a unit of the drawing is and sets the label size
    // in units from it. A narrow window enlarges the drawing (step-patch-sequence.css), which counts.
    useEffect(() => {
      const svg = root.current;
      if (!svg) return;
      const narrow = window.matchMedia("(max-width: 899px)");
      const measure = () => {
        const box = svg.getBoundingClientRect();
        if (!box.width) return;
        const unit = Math.min(box.width / W, box.height / H) * (narrow.matches ? 1.2578 : 1);
        const size = Math.min(13, Math.max(9.5, 8.6 + box.width * 0.0026));
        svg.style.setProperty("--f", `${(size / unit).toFixed(2)}px`);
      };
      const watch = new ResizeObserver(measure);
      watch.observe(svg);
      measure();
      return () => watch.disconnect();
    }, []);

    /** A moving part: kept by its track's name, and rendered where the finished repair has it. */
    const part = (key: string) => ({
      ref: (element: SVGElement | null) => {
        parts.current[key] = element;
      },
      style: poseStyle(TRACKS[key](STILL)),
    });
    /** A window's clip, rendered as the finished repair has it. */
    const clip = (key: string, y: number, height: number): ReactNode => {
      const { x, w } = WINDOWS[key](STILL);
      return (
        <clipPath id={`seq-${key}`}>
          <rect
            ref={(element) => {
              clips.current[key] = element;
            }}
            x={n(x)}
            y={y}
            width={n(w)}
            height={height}
          />
        </clipPath>
      );
    };

    const mid = TOP + (BOTTOM - TOP) / 2;
    const plies = ANGLES.map((_, ply) => ply);
    const cutPlies = plies.slice(0, CUT);
    const breakLine = (x: number) => `M${x} ${TOP - 16}V${mid - 14}L${x - 10} ${mid - 5}L${x + 10} ${mid + 5}L${x} ${mid + 14}V${BOTTOM + 16}`;
    const coverTop = TOP - COVER_T;
    const panel = { x: PLAN.x - 150, y: PLAN.y - 92, width: 300, height: 184 };

    return (
      <svg ref={root} className="an-fig seq" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="A stepped bonded repair in section: the damage mapped, the plies cut back in steps, the patch laid and cured, and the shear along its bond plotted under the allowable">
        <defs>
          {clip("reveal", 0, H)}
          {clip("bond", TOP - 40, BOTTOM - TOP)}
          {clip("verify", TOP - 40, BOTTOM - TOP)}
          {clip("curve", 0, PLOT.base + 4)}
          {cutPlies.map((ply) => (
            <clipPath key={ply} id={`seq-plan-${ply}`}>
              <rect {...ring(half(ply))} />
            </clipPath>
          ))}
          <clipPath id="seq-plan-cover">
            <rect {...ring(COVER)} />
          </clipPath>
        </defs>
        <g className="seq-all">
          {/* The laminate that stays: the four lower plies whole, the four upper ones either side of the cutout. */}
          <g>
            {plies.map((ply) =>
              ply < CUT ? (
                <g key={ply}>
                  <path className={texture(ply)} d={marks(ply, X0, CX - half(ply))} />
                  <path className={texture(ply)} d={marks(ply, CX + half(ply), X1)} />
                </g>
              ) : (
                <path key={ply} className={texture(ply)} d={marks(ply, X0, X1)} />
              ),
            )}
            {plies.slice(1).map((ply) =>
              ply < CUT ? (
                <path key={ply} className="fig-ghost" d={`M${X0} ${yOf(ply)}H${CX - half(ply - 1)}M${CX + half(ply - 1)} ${yOf(ply)}H${X1}`} />
              ) : (
                <path key={ply} className="fig-ghost" d={`M${X0} ${yOf(ply)}H${X1}`} />
              ),
            )}
            <path className="fig-line" d={`M${X0} ${TOP}H${CX - half(0)}M${CX + half(0)} ${TOP}H${X1}M${X0} ${BOTTOM}H${X1}`} />
            <path className="fig-thin" d={breakLine(X0) + breakLine(X1)} />
          </g>

          {/* The plies that come out, deepest first so the upper ones draw over it, each with the damage it carries. */}
          {cutPlies
            .slice()
            .reverse()
            .map((ply) => {
              const hurt = damage(ply);
              return (
                <g key={ply} {...part(`plug${ply}`)}>
                  <path className={texture(ply)} d={marks(ply, CX - half(ply), CX + half(ply))} />
                  <path className={ply === 0 ? "fig-line" : "fig-ghost"} d={`M${CX - half(ply)} ${yOf(ply)}H${CX + half(ply)}`} />
                  {ply < CUT - 1 && <path className="fig-ghost" d={`M${CX - half(ply)} ${yOf(ply + 1)}H${CX - half(ply + 1)}M${CX + half(ply + 1)} ${yOf(ply + 1)}H${CX + half(ply)}`} />}
                  <g clipPath="url(#seq-reveal)">
                    {hurt.lenses && <path className="seq-delam" d={hurt.lenses} />}
                    <path className="seq-crack" d={hurt.cracks} />
                  </g>
                </g>
              );
            })}

          {/* The cut's own edges, ply by ply. */}
          {cutPlies.map((ply) => (
            <path key={ply} className="fig-line" d={ledge(ply)} {...part(`ledge${ply}`)} />
          ))}

          {/* The patch: one repair ply for each ply taken out, at that ply's angle, and a cover ply over the cutout. */}
          {cutPlies
            .slice()
            .reverse()
            .map((ply) => (
              <g key={ply} {...part(`patch${ply}`)}>
                <rect className="seq-wash" x={CX - half(ply)} y={yOf(ply)} width={half(ply) * 2} height={T} />
                <path className={texture(ply, true)} d={marks(ply, CX - half(ply), CX + half(ply))} />
                <path className="seq-edge" d={`M${CX - half(ply)} ${yOf(ply)}H${CX + half(ply)}`} />
                <text className="fig-label is-accent seq-halo seq-mid seq-central" x={CX} y={yOf(ply) + T / 2}>
                  {angleLabel(ANGLES[ply])}
                </text>
              </g>
            ))}
          <path className="seq-adhesive" d={BOND} clipPath="url(#seq-bond)" />
          <g {...part("cover")}>
            <rect className="fig-solid" x={CX - COVER} y={coverTop} width={COVER * 2} height={COVER_T} />
            <rect className="seq-wash" x={CX - COVER} y={coverTop} width={COVER * 2} height={COVER_T} />
            <path className="seq-tex is-repair" d={`M${CX - COVER + 14} ${coverTop + 10}H${CX - 190}M${CX - 176} ${coverTop + 10}H${CX + 244}M${CX + 258} ${coverTop + 10}H${CX + COVER - 14}`} />
            <rect className="fig-accent" x={CX - COVER} y={coverTop} width={COVER * 2} height={COVER_T} />
          </g>
          <g {...part("verified")}>
            <path className="seq-verified" d={BOND} clipPath="url(#seq-verify)" />
          </g>

          {/* Step one: where the hit was, the boundary the scan sets, and its two measures. */}
          <g {...part("impact")}>
            <path className="fig-line" d={arrow(CX, TOP - 118, CX, TOP - 12, 13)} />
            <text className="fig-label seq-mid" x={CX} y={TOP - 132}>
              Impact
            </text>
          </g>
          <rect className="seq-bound" x={CX - DEEP} y={TOP - 8} width={DEEP * 2} height={CUT * T + 8} {...part("bound")} />
          <g {...part("dims1")}>
            <path className="fig-leader" d={`M${CX - DEEP} ${TOP - 16}V${TOP - 50}M${CX + DEEP} ${TOP - 16}V${TOP - 50}M${CX - DEEP} ${TOP - 40}H${CX + DEEP}${tick(CX - DEEP, TOP - 40)}${tick(CX + DEEP, TOP - 40)}`} />
            <text className="fig-label is-accent seq-mid" x={CX} y={TOP - 56}>
              Damage extent
            </text>
            <path className="fig-leader" d={`M${CX + DEEP + 8} ${TOP}H${CX + DEEP + 46}M${CX + DEEP + 8} ${yOf(CUT)}H${CX + DEEP + 46}M${CX + DEEP + 34} ${TOP}V${yOf(CUT)}${tick(CX + DEEP + 34, TOP)}${tick(CX + DEEP + 34, yOf(CUT))}`} />
            <text className="fig-label is-accent seq-halo seq-central" x={CX + DEEP + 56} y={TOP + (CUT * T) / 2}>
              Depth · {CUT} plies
            </text>
          </g>

          {/* Step two: one step's length. */}
          <g {...part("stepDim")}>
            <path
              className="fig-leader"
              d={`M${CX + half(1)} ${yOf(1) - 6}V${TOP - 58}M${CX + half(0)} ${TOP - 8}V${TOP - 58}M${CX + half(1)} ${TOP - 46}H${CX + half(0)}${tick(CX + half(1), TOP - 46)}${tick(CX + half(0), TOP - 46)}`}
            />
            <text className="fig-label is-accent seq-mid" x={CX + (half(0) + half(1)) / 2} y={TOP - 70}>
              L · step length
            </text>
          </g>

          {/* Step three: what goes back in. */}
          <g {...part("bondNote")}>
            <path className="fig-leader" d={`M${CX - half(0)} ${TOP + T / 2}V${TOP - 44}`} />
            <circle className="fig-dot" cx={CX - half(0)} cy={TOP + T / 2} r="4" />
            <text className="fig-label is-accent seq-end" x={CX - half(0) + 8} y={TOP - 56}>
              Adhesive<tspan className="seq-wide"> film</tspan>
            </text>
          </g>
          <text className="fig-label seq-mid" x={CX} y={TOP - 150} {...part("matchNote")}>
            Repair plies match the parent angles
          </text>
          <g {...part("coverNote")}>
            <path className="fig-leader" d={`M${CX + COVER - 14} ${coverTop + COVER_T / 2}V${TOP - 64}`} />
            <circle className="fig-dot" cx={CX + COVER - 14} cy={coverTop + COVER_T / 2} r="4" />
            <text className="fig-label is-accent seq-end" x={CX + COVER - 4} y={TOP - 76}>
              Cover ply
            </text>
          </g>

          {/* Step four: the cure. A heat blanket on the patch, a vacuum bag over both, sealed to the skin. */}
          <g {...part("blanket")}>
            <rect className="fig-thin" x={CX - 440} y={coverTop - 30} width="880" height="20" />
            <g {...part("heat")}>
              <path className="seq-heater" d={`M${CX - 432} ${coverTop - 14}${Array.from({ length: 72 }, (_, i) => `L${CX - 426 + i * 12} ${coverTop - (i % 2 ? 14 : 26)}`).join("")}L${CX + 432} ${coverTop - 14}`} />
            </g>
          </g>
          <g {...part("bag")}>
            <path className="fig-line" d={`M${CX - 548} ${TOP}H${CX - 520}C${CX - 496} ${TOP} ${CX - 500} ${TOP - 96} ${CX - 468} ${TOP - 96}H${CX + 468}C${CX + 500} ${TOP - 96} ${CX + 496} ${TOP} ${CX + 520} ${TOP}H${CX + 548}`} />
            <rect className="fig-solid" x={CX - 544} y={TOP - 8} width="30" height="8" />
            <rect className="fig-line" x={CX - 544} y={TOP - 8} width="30" height="8" />
            <rect className="fig-solid" x={CX + 514} y={TOP - 8} width="30" height="8" />
            <rect className="fig-line" x={CX + 514} y={TOP - 8} width="30" height="8" />
            <rect className="fig-solid" x={CX - 14} y={TOP - 108} width="28" height="12" />
            <path className="fig-line" d={`M${CX - 14} ${TOP - 96}v-12h28v12${arrow(CX, TOP - 108, CX, TOP - 142, 9)}`} />
          </g>
          <g {...part("cureNotes")}>
            <text className="fig-label" x={CX - 466} y={TOP - 110}>
              Vacuum bag
            </text>
            <path className="fig-leader" d={`M${CX + 400} ${TOP - 104}V${coverTop - 20}`} />
            <circle className="fig-dot" cx={CX + 400} cy={coverTop - 20} r="4" />
            <text className="fig-label seq-end" x={CX + 466} y={TOP - 110}>
              Heat blanket
            </text>
          </g>
          <text className="fig-label is-accent seq-mid" x={CX} y={TOP - 62} {...part("cleanNote")}>
            Bond scanned · no indication
          </text>

          {/* The probes of steps one and four. */}
          <g {...part("probe1")}>
            <Probe label="Scan" />
          </g>
          <g {...part("probe2")}>
            <Probe rise={COVER_T} label="Scan" />
          </g>

          {/* Step five: the laminate in tension, and the shear along the bond against the allowable. */}
          <path
            className="seq-drop"
            d={cutPlies.map((ply) => `M${CX - half(ply)} ${coverTop - 8}V${n(shearY(half(ply)) + 5)}M${CX + half(ply)} ${coverTop - 8}V${n(shearY(half(ply)) + 5)}`).join("")}
            {...part("drops")}
          />
          <g {...part("axes")}>
            <path className="fig-thin" d={`M${PLOT.left} ${PLOT.allow - 34}V${PLOT.base}H${PLOT.right}`} />
            <text className="fig-label is-blue seq-raw" x={PLOT.left + 14} y={PLOT.allow - 46}>
              BONDLINE SHEAR τ
            </text>
          </g>
          <g {...part("allow")}>
            <path className="seq-allow" d={`M${PLOT.left} ${PLOT.allow}H${PLOT.right}`} />
            <text className="fig-label seq-end" x={PLOT.right} y={PLOT.allow} dy="-0.6em">
              Allowable
            </text>
          </g>
          <g clipPath="url(#seq-curve)">
            <path className="seq-area" d={`${CURVE}Z`} />
            <path className="seq-curve" d={CURVE} />
          </g>
          <g {...part("margin")}>
            <path className="fig-leader" d={`M${CX + half(0) + 18} ${PLOT.allow}V${n(shearY(half(0)))}M${CX + half(0) + 11} ${PLOT.allow}h14M${CX + half(0) + 11} ${n(shearY(half(0)))}h14`} />
            <circle className="fig-dot" cx={CX + half(0)} cy={n(shearY(half(0)))} r="4" />
            <circle className="fig-dot" cx={CX - half(0)} cy={n(shearY(half(0)))} r="4" />
            <text className="fig-label is-accent seq-central" x={CX + half(0) + 34} y={(PLOT.allow + shearY(half(0))) / 2}>
              Margin
            </text>
          </g>
          <g {...part("loadLeft")}>
            <g className="seq-wide">
              <path className="seq-load" d={[1, 4, 7].map((row) => arrow(X0 - 16, TOP + row * T, X0 - 122, TOP + row * T, 15)).join("")} />
              <text className="fig-label is-blue seq-mid" x={X0 - 70} y={TOP - 16}>
                Load
              </text>
            </g>
            <g className="seq-narrow">
              <path className="seq-load" d={arrow(CX - COVER - 40, TOP - 34, CX - COVER - 190, TOP - 34, 24)} />
              <text className="fig-label is-blue seq-mid" x={CX - COVER - 115} y={TOP - 54}>
                Load
              </text>
            </g>
          </g>
          <g {...part("loadRight")}>
            <g className="seq-wide">
              <path className="seq-load" d={[1, 4, 7].map((row) => arrow(X1 + 16, TOP + row * T, X1 + 122, TOP + row * T, 15)).join("")} />
              <text className="fig-label is-blue seq-mid" x={X1 + 70} y={TOP - 16}>
                Load
              </text>
            </g>
            <g className="seq-narrow">
              <path className="seq-load" d={arrow(CX + COVER + 40, TOP - 34, CX + COVER + 190, TOP - 34, 24)} />
              <text className="fig-label is-blue seq-mid" x={CX + COVER + 115} y={TOP - 54}>
                Load
              </text>
            </g>
          </g>

          {/* The plies' angles, down the left end as on the hero's figure. */}
          <g>
            {plies.map((ply) => (
              <text key={ply} className="fig-label seq-halo seq-central" x={X0 + 18} y={yOf(ply) + T / 2}>
                {angleLabel(ANGLES[ply])}
              </text>
            ))}
          </g>
          <text className="fig-label" x={X0} y={BOTTOM + 66}>
            Section A–A
            <tspan className="is-faint seq-wide" x={X0} dy="1.9em">
              [0/+45/90/−45]s · eight plies
            </tspan>
          </text>

          {/* The plan view: the same repair from above, and the line the section is cut on. */}
          <g className="seq-inset">
            <rect className="fig-ghost" {...panel} />
            <text className="fig-label is-faint seq-wide" x={panel.x} y={panel.y - 14}>
              Plan view
            </text>
            {cutPlies
              .slice()
              .reverse()
              .map((ply) => (
                <g key={ply} {...part(`planPly${ply}`)}>
                  <rect className="seq-disc" {...ring(half(ply))} />
                  <path className="seq-hatch" d={planHatch(ANGLES[ply])} clipPath={`url(#seq-plan-${ply})`} />
                </g>
              ))}
            <g {...part("planCover")}>
              <rect className="seq-disc" {...ring(COVER)} />
              <path className="seq-hatch" d={planHatch(0)} clipPath="url(#seq-plan-cover)" />
              <rect className="fig-accent" {...ring(COVER)} />
            </g>
            {cutPlies.map((ply) => (
              <rect key={ply} className="fig-thin" {...ring(half(ply))} {...part(`planRing${ply}`)} />
            ))}
            <path className="seq-bound" d={`M${PLAN.x - 40} ${PLAN.y - 6}C${PLAN.x - 36} ${PLAN.y - 30} ${PLAN.x + 30} ${PLAN.y - 34} ${PLAN.x + 40} ${PLAN.y - 4}C${PLAN.x + 44} ${PLAN.y + 24} ${PLAN.x - 34} ${PLAN.y + 32} ${PLAN.x - 40} ${PLAN.y - 6}Z`} {...part("planDamage")} />
            <path className="fig-line" d={`M${PLAN.x - 6} ${PLAN.y - 6}l12 12M${PLAN.x + 6} ${PLAN.y - 6}l-12 12`} {...part("planImpact")} />
            <line className="fig-accent" x1={PLAN.x} y1={panel.y} x2={PLAN.x} y2={panel.y + panel.height} {...part("planScan")} />
            <path className="fig-centre" d={`M${panel.x - 14} ${PLAN.y}H${panel.x + panel.width + 14}`} />
            <path className="fig-line" d={`M${panel.x - 14} ${PLAN.y}v-16M${panel.x + panel.width + 14} ${PLAN.y}v-16`} />
            <text className="fig-label seq-mid" x={panel.x - 14} y={PLAN.y - 26}>
              A
            </text>
            <text className="fig-label seq-mid" x={panel.x + panel.width + 14} y={PLAN.y - 26}>
              A
            </text>
            <path className="seq-load" d={arrow(panel.x + 6, panel.y + panel.height + 16, panel.x - 30, panel.y + panel.height + 16, 9) + arrow(panel.x + panel.width - 6, panel.y + panel.height + 16, panel.x + panel.width + 30, panel.y + panel.height + 16, 9)} {...part("planLoad")} />
          </g>
        </g>
      </svg>
    );
  }),
);
