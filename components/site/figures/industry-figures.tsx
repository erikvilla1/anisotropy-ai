"use client";

import type { CSSProperties } from "react";
import { Hatch } from "./hatch";
import "./figures.css";
import "./industry-figures.css";

/* The three industry drawings (ADR-0228), one for each industry of lib/site-content.ts: a fighter in plan view, a satellite
 * on orbit and the fins at the aft end of a rocket. Each is a drawing sheet on black in the marks of figures.css: the part
 * in white hairlines, the composite parts the list names in green ply lines with a callout each, and blue only for a load.
 * None of them traces a real vehicle; they are generic arrangements.
 *
 * A drawing draws itself in when it becomes the one shown (`active`, which sets `data-on`): outline first, then the
 * structure inside, then the green parts and their callouts, each a little later than the last (`--d`, in seconds). When it
 * is no longer shown it goes back to nothing, so the next turn draws it again. */

type Pt = readonly [number, number];
type V3 = readonly [number, number, number];

/** A mark's wait before it draws, in seconds. */
const wait = (seconds: number) => ({ "--d": seconds }) as CSSProperties;
const r1 = (n: number) => Math.round(n * 10) / 10;
const line = (points: readonly Pt[], close = false) => points.map(([x, y], i) => `${i ? "L" : "M"}${r1(x)} ${r1(y)}`).join(" ") + (close ? " Z" : "");
/** The other half of a drawing that is the same on both sides of the plate's centre line. */
const MIRROR = "translate(800 0) scale(-1 1)";

/** A callout: a dot on the part, a leader out to clear paper, and the part's name. `side` is the side the words grow to.
 * A `minor` callout is dropped on a phone, where only the parts the list names keep their words. */
function Callout({ at, via, end, side, lines, delay, minor = false }: { at: Pt; via?: Pt; end: Pt; side: "left" | "right"; lines: readonly string[]; delay: number; minor?: boolean }) {
  const x = end[0] + (side === "right" ? 8 : -8);
  const first = 0.34 - (lines.length - 1) * 0.6;
  return (
    <g className={minor ? "ind-minor" : undefined}>
      <path className="fig-leader fig-draw" pathLength={1} d={line(via ? [at, via, end] : [at, end])} style={wait(delay)} />
      <circle className="fig-dot fig-fade" cx={at[0]} cy={at[1]} r={3} style={wait(delay)} />
      <text className="fig-label ind-label fig-fade" x={x} y={end[1]} textAnchor={side === "right" ? "start" : "end"} style={wait(delay + 0.2)}>
        {lines.map((words, index) => (
          <tspan key={words} x={x} dy={`${index ? 1.2 : first}em`}>
            {words}
          </tspan>
        ))}
      </text>
    </g>
  );
}

/** The sheet's own title, small in a corner, as a drawing names its view. */
function Title({ x, y, children, anchor = "start" }: { x: number; y: number; children: string; anchor?: "start" | "end" | "middle" }) {
  return (
    <text className="fig-label ind-title is-faint ind-minor fig-fade" x={x} y={y} textAnchor={anchor} style={wait(0.3)}>
      {children}
    </text>
  );
}

/* ------------------------------------------------------------------------------------------------------------------------
 * 1. Fixed-wing aircraft: a single-engine fighter or trainer from above, nose up. The right wing carries the parts we work
 *    on (the skin of the wing box, a trailing-edge control surface); the left wing shows what lies under the skin (spars
 *    and ribs) and the fuselage an access panel.
 * ---------------------------------------------------------------------------------------------------------------------- */

/** The right half of the outline, nose to nozzle: radome, forward fuselage, the lip of a side intake, a short root
 * extension, the wing, the aft fuselage, an all-moving tailplane, the nozzle. The wing's leading edge runs (442, 250) to
 * (566, 349) and its trailing edge (566, 388) to (440, 400); the spars, hinge lines and zones below are set at fractions
 * of the chord between them. */
const AIR_HALF =
  "M400 50 C403 60 409.5 84 414 112 L420 160 L422 187 L433.5 199.5 Q437.6 204 438 211 L438.6 229 Q440 245.5 447 254 L564.5 347.8 Q568.5 351 568.5 356.5 L568.5 383.5 Q568.5 388 564 388.4 L440 400 C440 430 436.5 446 432 456 L504 506 L504 530 L427 514 C424.5 528 420.5 540 418 548 L400 548";
const AIR_SKIN = "M444 282.5 L556 351.8 L556 374.2 L444 352.8 Z";
const AIR_FLAP = "M452 368.2 L540 377.2 L540 390.6 L452 398.9 Z";

/** One side of the aircraft: its outline and the lines both wings share (the intake duct and the wing's root at the
 * fuselage side, the hinge lines of the leading-edge flap and the trailing-edge surface, the tailplane's spar and pivot). */
function AirSide({ flip = false }: { flip?: boolean }) {
  return (
    <g transform={flip ? MIRROR : undefined}>
      <path className="fig-line fig-draw" pathLength={1} d={AIR_HALF} style={wait(0.05)} />
      <path className="fig-thin fig-draw" pathLength={1} d="M422 188 L425.5 215 Q428 240 440 252 L440 400" style={wait(0.45)} />
      <path className="fig-thin fig-draw" pathLength={1} d="M446 272.1 L560 350.8" style={wait(0.55)} />
      <path className="fig-thin fig-draw" pathLength={1} d="M452 398.9 L452 368.2 L540 377.2 L540 390.6" style={wait(0.6)} />
      <path className="fig-thin fig-draw" pathLength={1} d="M433 478 L500 520" style={wait(0.65)} />
      <circle className="fig-thin fig-fade" cx={437.5} cy={487} r={2.6} style={wait(0.8)} />
    </g>
  );
}

export function AircraftFigure({ active }: { active: boolean }) {
  return (
    <svg className="an-fig an-ind" viewBox="0 0 800 600" role="img" aria-label="A fighter aircraft from above. The skin of the wing box, a trailing-edge control surface and an access panel are marked as composite parts." data-on={active ? "" : undefined}>
      <defs>
        <Hatch id="ind-air-skin" angle={-22} gap={6.5} opacity={0.8} />
        <Hatch id="ind-air-flap" angle={45} gap={5} opacity={0.8} />
        <Hatch id="ind-air-panel" angle={-45} gap={5} opacity={0.8} />
      </defs>
      <Title x={26} y={40}>
        Plan view
      </Title>
      <path className="fig-centre fig-fade" d="M400 22 L400 578" style={wait(0)} />
      <path className="fig-line fig-draw" pathLength={1} d="M400 50 L400 36" style={wait(0)} />

      <AirSide />
      <AirSide flip />

      {/* Along the centre: canopy, the fin seen edge on, the nozzle. */}
      <path className="fig-thin fig-draw" pathLength={1} d="M400 116 C409 118 413 140 413 162 C413 184 408 200 400 207 C392 200 387 184 387 162 C387 140 391 118 400 116 Z" style={wait(0.4)} />
      <path className="fig-thin fig-draw" pathLength={1} d="M388.6 146 Q400 138.5 411.4 146" style={wait(0.5)} />
      <path className="fig-thin fig-draw" pathLength={1} d="M388.4 98 Q400 93.5 411.6 98" style={wait(0.45)} />
      <path className="fig-thin fig-draw" pathLength={1} d="M394 214 L393 262 M406 214 L407 262 M393 336 L395.5 384 M407 336 L404.5 384" style={wait(0.6)} />
      <path className="fig-thin fig-draw" pathLength={1} d="M400 386 L402.6 430 L402.6 508 L400 518 L397.4 508 L397.4 430 Z" style={wait(0.5)} />
      <path className="fig-thin fig-draw" pathLength={1} d="M377.5 530 L422.5 530 M389 530 L390.6 548 M411 530 L409.4 548" style={wait(0.7)} />

      {/* Under the left wing's skin: three spars and the ribs between them. */}
      <g transform={MIRROR}>
        <path className="fig-hidden fig-fade" d="M440 280 L560 354.2 M440 316 L560 364.6 M440 352 L560 374.9" style={wait(0.8)} />
        <path className="fig-hidden fig-fade" d="M470 298.6 L470 357.7 M500 317.1 L500 363.4 M530 335.7 L530 369.2" style={wait(0.9)} />
      </g>

      {/* The composite parts. */}
      <g className="fig-fade" style={wait(0.95)}>
        <path className="ind-wash" d={AIR_SKIN} />
        <path d={AIR_SKIN} fill="url(#ind-air-skin)" />
        <path className="ind-wash" d={AIR_FLAP} />
        <path d={AIR_FLAP} fill="url(#ind-air-flap)" />
        <rect className="ind-wash" x={367} y={270} width={24} height={58} rx={4} />
        <rect x={367} y={270} width={24} height={58} rx={4} fill="url(#ind-air-panel)" />
      </g>
      <path className="fig-accent fig-draw" pathLength={1} d={AIR_SKIN} style={wait(0.9)} />
      <path className="fig-accent fig-draw" pathLength={1} d={AIR_FLAP} style={wait(1)} />
      <rect className="fig-accent fig-draw" pathLength={1} x={367} y={270} width={24} height={58} rx={4} style={wait(1.05)} />

      <Callout at={[500, 339]} via={[566, 234]} end={[612, 234]} side="right" lines={["Wing skin"]} delay={1.15} />
      <Callout at={[500, 384]} via={[566, 456]} end={[612, 456]} side="right" lines={["Control", "surface"]} delay={1.25} />
      <Callout at={[379, 299]} via={[234, 234]} end={[188, 234]} side="left" lines={["Access", "panel"]} delay={1.35} />
      <Callout at={[300, 340.3]} via={[234, 456]} end={[188, 456]} side="left" lines={["Spars", "and ribs"]} delay={1.45} minor />
    </svg>
  );
}

/* ------------------------------------------------------------------------------------------------------------------------
 * 2. Satellites and spacecraft: a bus with two solar array wings, a dish on an arm and a deployed boom, seen from above and
 *    to one side. The model is set out in three dimensions and projected here, so every part sits where it would.
 *
 *    Axes: x along the arrays, y away from the viewer, z up. The view is parallel (no perspective): turned 24° about z and
 *    looked down on from 28°. The sines are written out so that the server and every browser draw the same numbers.
 * ---------------------------------------------------------------------------------------------------------------------- */

const CA = 0.9135;
const SA = -0.4067;
const CE = 0.8829;
const SE = 0.4695;
const SAT_SCALE = 79;
const SAT_AT: Pt = [404, 330];

/** A direction of the model as it lies on the sheet. */
const lie = ([x, y, z]: V3): Pt => {
  const away = -x * SA + y * CA;
  return [SAT_SCALE * (x * CA + y * SA), -SAT_SCALE * (z * CE + away * SE)];
};
/** A point of the model on the sheet. */
const put = (v: V3): Pt => {
  const [x, y] = lie(v);
  return [r1(SAT_AT[0] + x), r1(SAT_AT[1] + y)];
};
const shape = (points: readonly V3[], close = true) => line(points.map(put), close);
const add = (a: V3, b: V3, k = 1): V3 => [a[0] + k * b[0], a[1] + k * b[1], a[2] + k * b[2]];
const unit = (v: V3): V3 => {
  const length = Math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
  return [v[0] / length, v[1] / length, v[2] / length];
};
const cross = (a: V3, b: V3): V3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];

/* The bus: a box, of which the top, the front (toward the viewer) and the left side show. */
const HX = 0.56;
const HY = 0.56;
const HZ = 0.82;
const BUS_FRONT = shape([[-HX, -HY, -HZ], [HX, -HY, -HZ], [HX, -HY, HZ], [-HX, -HY, HZ]]);
const BUS_LEFT = shape([[-HX, HY, -HZ], [-HX, -HY, -HZ], [-HX, -HY, HZ], [-HX, HY, HZ]]);
const BUS_TOP = shape([[-HX, -HY, HZ], [HX, -HY, HZ], [HX, HY, HZ], [-HX, HY, HZ]]);
const BUS_PANEL = shape([[-0.42, -HY, -0.64], [0.42, -HY, -0.64], [0.42, -HY, 0.64], [-0.42, -HY, 0.64]]);
/** What the left side carries: a radiator's louvres, as thin lines. */
const BUS_LOUVRES = [-0.36, -0.12, 0.12, 0.36].map((z) => shape([[-HX, -0.36, z], [-HX, 0.36, z]], false)).join(" ");
/** On the top deck: a small square housing. */
const BUS_DECK = shape([[0.12, -0.3, HZ], [0.4, -0.3, HZ], [0.4, -0.02, HZ], [0.12, -0.02, HZ]]);

/* The arrays: on each side a yoke and three panels in a row along x, leaning back a little from upright. */
const LEAN_Y = 0.309;
const LEAN_Z = 0.951;
const PANEL_W = 1.1;
const PANEL_GAP = 0.05;
const PANEL_H = 0.96;
const YOKE = 0.56;
/** A point of an array wing: `x` along the wing, `s` up the panel. */
const onWing = (x: number, s: number): V3 => [x, s * LEAN_Y, s * LEAN_Z];
function wing(sign: 1 | -1) {
  const start = sign * (HX + YOKE);
  const panels = [0, 1, 2].map((index) => {
    const a = start + sign * index * (PANEL_W + PANEL_GAP);
    const b = a + sign * PANEL_W;
    const third = (b - a) / 3;
    return {
      outline: shape([onWing(a, -PANEL_H), onWing(b, -PANEL_H), onWing(b, PANEL_H), onWing(a, PANEL_H)]),
      cells: [shape([onWing(a, 0), onWing(b, 0)], false), shape([onWing(a + third, -PANEL_H), onWing(a + third, PANEL_H)], false), shape([onWing(a + 2 * third, -PANEL_H), onWing(a + 2 * third, PANEL_H)], false)].join(" "),
    };
  });
  const root: V3 = [sign * HX, 0, 0];
  const yoke = [shape([root, onWing(start, -0.6)], false), shape([root, onWing(start, 0.6)], false), shape([onWing(sign * (HX + YOKE * 0.55), -0.33), onWing(sign * (HX + YOKE * 0.55), 0.33)], false)].join(" ");
  return { panels, yoke };
}
const WING_RIGHT = wing(1);
const WING_LEFT = wing(-1);

/* The dish: a shallow paraboloid of radius R and depth H whose rim is centred at DISH_AT, open along DISH_AXIS (up and a
 * little toward the viewer, so its inside shows). A ring of the dish is a circle, and a circle lies on the sheet as an
 * ellipse, drawn here as four curves from two of its half-diameters. */
const DISH_AT: V3 = [-0.7, 0.9, 2.22];
const DISH_AXIS = unit([-0.2, -0.04, 0.98]);
const DISH_R = 1.14;
const DISH_H = 0.27;
const DISH_E1 = unit(add([1, 0, 0], DISH_AXIS, -DISH_AXIS[0]));
const DISH_E2 = cross(DISH_AXIS, DISH_E1);
/** A point of the dish's surface at radius `r`, a twelfth of a turn `k` round. */
const TURN: readonly Pt[] = [[1, 0], [0.866, 0.5], [0.5, 0.866], [0, 1], [-0.5, 0.866], [-0.866, 0.5], [-1, 0], [-0.866, -0.5], [-0.5, -0.866], [0, -1], [0.5, -0.866], [0.866, -0.5]];
const dishCentre = (r: number): V3 => add(DISH_AT, DISH_AXIS, -DISH_H * (1 - (r * r) / (DISH_R * DISH_R)));
const onDish = (r: number, k: number): V3 => add(add(dishCentre(r), DISH_E1, r * TURN[k][0]), DISH_E2, r * TURN[k][1]);
/** A circle of radius `r` about `centre`, square to the dish's axis, as it lies on the sheet. */
function ring(centre: V3, r: number) {
  const [cx, cy] = put(centre);
  const [ax, ay] = lie([DISH_E1[0] * r, DISH_E1[1] * r, DISH_E1[2] * r]);
  const [bx, by] = lie([DISH_E2[0] * r, DISH_E2[1] * r, DISH_E2[2] * r]);
  const k = 0.5523;
  const p = (a: number, b: number) => `${r1(cx + a * ax + b * bx)} ${r1(cy + a * ay + b * by)}`;
  return `M${p(1, 0)} C${p(1, k)} ${p(k, 1)} ${p(0, 1)} C${p(-k, 1)} ${p(-1, k)} ${p(-1, 0)} C${p(-1, -k)} ${p(-k, -1)} ${p(0, -1)} C${p(k, -1)} ${p(1, -k)} ${p(1, 0)} Z`;
}
const DISH_RIM = ring(DISH_AT, DISH_R);
const DISH_MID = ring(dishCentre(DISH_R * 0.56), DISH_R * 0.56);
const DISH_HUB = ring(dishCentre(DISH_R * 0.14), DISH_R * 0.14);
const DISH_RIBS = TURN.map((_, k) => shape([0.14, 0.4, 0.62, 0.82, 1].map((f) => onDish(DISH_R * f, k)), false)).join(" ");
/** The feed's own small reflector, held over the dish on three struts. */
const FEED_AT: V3 = add(dishCentre(0), DISH_AXIS, 0.8);
const FEED = ring(FEED_AT, 0.13);
const FEED_STRUTS = [2, 6, 10].map((k) => shape([onDish(DISH_R, k), FEED_AT], false)).join(" ");
/** The arm that holds the dish off the top deck. */
const DISH_ARM = shape([[-0.3, 0.3, HZ], [-0.52, 0.72, 1.5], dishCentre(0)], false);

/* The boom: a lattice mast deployed from the front of the bus, down and toward the viewer, with an instrument at its end.
 * A square lattice seen from the side is two long members with battens and diagonals between, so it is drawn flat. */
const BOOM = (() => {
  const from = put([0.18, -HY, -0.5]);
  const to = put([0.44, -2.4, -2.05]);
  const dx = to[0] - from[0];
  const dy = to[1] - from[1];
  const length = Math.sqrt(dx * dx + dy * dy);
  const along: Pt = [dx / length, dy / length];
  const across: Pt = [-along[1], along[0]];
  const half = 5.2;
  const bays = 9;
  const at = (t: number, side: number): Pt => [from[0] + along[0] * t + across[0] * side * half, from[1] + along[1] * t + across[1] * side * half];
  const step = length / bays;
  const longerons = `${line([at(0, -1), at(length, -1)])} ${line([at(0, 1), at(length, 1)])}`;
  const lattice: string[] = [];
  for (let bay = 0; bay <= bays; bay++) {
    lattice.push(line([at(bay * step, -1), at(bay * step, 1)]));
    if (bay < bays) lattice.push(line([at(bay * step, bay % 2 ? 1 : -1), at((bay + 1) * step, bay % 2 ? -1 : 1)]));
  }
  const box = line([at(length, -1.9), at(length + 15, -1.9), at(length + 15, 1.9), at(length, 1.9)], true);
  return { longerons, lattice: lattice.join(" "), box, mid: at(length * 0.62, 1) as Pt, tip: at(length + 7, 0) as Pt };
})();

export function SatelliteFigure({ active }: { active: boolean }) {
  return (
    <svg className="an-fig an-ind" viewBox="0 0 800 600" role="img" aria-label="A satellite with its solar arrays, dish and boom deployed. The reflector, a panel of the bus and the substrate of a solar array panel are marked as composite parts." data-on={active ? "" : undefined}>
      <defs>
        <Hatch id="ind-sat-bus" angle={50} gap={5.5} opacity={0.8} />
        <Hatch id="ind-sat-array" angle={56} gap={6.5} opacity={0.8} />
        <Hatch id="ind-sat-array-2" angle={-33} gap={6.5} opacity={0.4} />
      </defs>
      <Title x={26} y={40}>
        On orbit, deployed
      </Title>
      {/* The orbit: one faint arc behind everything. */}
      <path className="fig-ghost fig-draw" pathLength={1} d="M-20 486 C190 596 610 566 830 300" style={wait(0)} />

      {/* The far wing first, so the bus covers where it joins. */}
      <path className="fig-line fig-draw" pathLength={1} d={WING_RIGHT.yoke} style={wait(0.1)} />
      {WING_RIGHT.panels.map((panel, index) => (
        <g key={index}>
          <path className="fig-solid" d={panel.outline} />
          {index < 2 ? <path className="fig-ghost fig-fade" d={panel.cells} style={wait(0.75 + index * 0.08)} /> : null}
          <path className="fig-line fig-draw" pathLength={1} d={panel.outline} style={wait(0.12 + index * 0.08)} />
        </g>
      ))}

      {/* The dish's arm, then the bus. */}
      <path className="fig-line fig-draw" pathLength={1} d={DISH_ARM} style={wait(0.2)} />
      <path className="fig-solid" d={BUS_LEFT} />
      <path className="fig-solid" d={BUS_FRONT} />
      <path className="fig-solid" d={BUS_TOP} />
      <path className="fig-line fig-draw" pathLength={1} d={BUS_TOP} style={wait(0.05)} />
      <path className="fig-line fig-draw" pathLength={1} d={BUS_LEFT} style={wait(0.1)} />
      <path className="fig-line fig-draw" pathLength={1} d={BUS_FRONT} style={wait(0.15)} />
      <path className="fig-thin fig-draw" pathLength={1} d={BUS_LOUVRES} style={wait(0.6)} />
      <path className="fig-thin fig-draw" pathLength={1} d={BUS_DECK} style={wait(0.6)} />

      {/* The boom, in front of the bus. */}
      <path className="fig-line fig-draw" pathLength={1} d={BOOM.longerons} style={wait(0.45)} />
      <path className="fig-thin fig-fade" d={BOOM.lattice} style={wait(0.85)} />
      <path className="fig-line fig-draw" pathLength={1} d={BOOM.box} style={wait(0.8)} />

      {/* The near wing. */}
      <path className="fig-line fig-draw" pathLength={1} d={WING_LEFT.yoke} style={wait(0.1)} />
      {WING_LEFT.panels.map((panel, index) => (
        <g key={index}>
          <path className="fig-solid" d={panel.outline} />
          <path className="fig-ghost fig-fade" d={panel.cells} style={wait(0.75 + index * 0.08)} />
          <path className="fig-line fig-draw" pathLength={1} d={panel.outline} style={wait(0.12 + index * 0.08)} />
        </g>
      ))}

      {/* The dish, over all. */}
      <path className="fig-solid" d={DISH_RIM} />
      <path className="fig-accent ind-gore fig-draw" pathLength={1} d={DISH_RIBS} style={wait(0.7)} />
      <path className="fig-thin fig-draw" pathLength={1} d={DISH_MID} style={wait(0.7)} />
      <path className="fig-thin fig-draw" pathLength={1} d={DISH_HUB} style={wait(0.7)} />
      <path className="fig-line fig-draw" pathLength={1} d={DISH_RIM} style={wait(0.1)} />

      {/* The composite parts. */}
      <g className="fig-fade" style={wait(0.95)}>
        <path className="ind-wash" d={DISH_RIM} />
        <path className="ind-wash" d={BUS_PANEL} />
        <path d={BUS_PANEL} fill="url(#ind-sat-bus)" />
        <path className="ind-wash" d={WING_RIGHT.panels[2].outline} />
        <path d={WING_RIGHT.panels[2].outline} fill="url(#ind-sat-array)" />
        <path d={WING_RIGHT.panels[2].outline} fill="url(#ind-sat-array-2)" />
      </g>
      <path className="fig-accent fig-draw" pathLength={1} d={DISH_RIM} style={wait(0.9)} />
      <path className="fig-accent fig-draw" pathLength={1} d={BUS_PANEL} style={wait(1)} />
      <path className="fig-accent fig-draw" pathLength={1} d={WING_RIGHT.panels[2].outline} style={wait(1.05)} />
      <path className="fig-thin fig-draw" pathLength={1} d={FEED_STRUTS} style={wait(0.8)} />
      <path className="fig-solid" d={FEED} />
      <path className="fig-line fig-draw" pathLength={1} d={FEED} style={wait(0.9)} />

      <Callout at={put(onDish(DISH_R * 0.82, 7))} via={[214, 118]} end={[176, 118]} side="left" lines={["Reflector"]} delay={1.15} />
      <Callout at={put([-0.1, -HY, -0.3])} via={[262, 508]} end={[214, 508]} side="left" lines={["Bus panel"]} delay={1.25} />
      <Callout at={put(onWing(HX + YOKE + 2 * (PANEL_W + PANEL_GAP) + PANEL_W * 0.5, -0.45))} via={[596, 446]} end={[628, 446]} side="right" lines={["Array", "substrate"]} delay={1.35} />
      <Callout at={BOOM.mid} via={[560, 528]} end={[592, 528]} side="right" lines={["Deployed", "boom"]} delay={1.45} minor />
    </svg>
  );
}

/* ------------------------------------------------------------------------------------------------------------------------
 * 3. Fins and control surfaces: at the left the aft end of a rocket with its four fins, from the side; at the right one fin
 *    enlarged (detail A) and opened up: the skin's two ply directions peeled back in steps to the core, the fitting at the
 *    root that bolts it to the body, and under it the load the fin carries along its span.
 * ---------------------------------------------------------------------------------------------------------------------- */

/* The detail fin: root along x = 420, leading edge at the top. */
const FIN = "M420 110 L624 278 L624 446 L420 470 Z";
const FIN_FITTING = "M420 110 L450 134.7 L450 466.5 L420 470 Z";
const FIN_PLY_1 = "M450 152.8 L512 203.9 L512 451.2 L450 458.5 Z";
const FIN_PLY_2 = "M512 203.9 L552 236.8 L552 446.5 L512 451.2 Z";
const FIN_CORE = "M552 236.8 L608 282.9 L608 439.9 L552 446.5 Z";
/** Inside the outline: the leading-edge cap, the closing rib at the tip and the trailing-edge wedge. */
const FIN_CLOSEOUTS = "M450 152.8 L608 282.9 L608 439.9 L450 458.5";
/** The load along the span, root to tip: most at the root, none at the tip. */
const LOAD_BASE = 560;
const LOAD_FROM = 450;
const LOAD_SPAN = 174;
const loadAt = (x: number) => LOAD_BASE - 46 * Math.sqrt(Math.max(0, 1 - ((x - LOAD_FROM) / LOAD_SPAN) ** 2));
const LOAD_CURVE = line(Array.from({ length: 30 }, (_, i) => [LOAD_FROM + (LOAD_SPAN * i) / 29, loadAt(LOAD_FROM + (LOAD_SPAN * i) / 29)] as Pt));
const LOAD_AREA = `${LOAD_CURVE} L${LOAD_FROM + LOAD_SPAN} ${LOAD_BASE} L${LOAD_FROM} ${LOAD_BASE} Z`;
const LOAD_ARROWS = [468, 502, 536, 570, 600];

export function FinFigure({ active }: { active: boolean }) {
  return (
    <svg className="an-fig an-ind" viewBox="0 0 800 600" role="img" aria-label="The aft end of a rocket with its fins, and one fin enlarged and opened up to show its skin plies, its core and the fitting at its root." data-on={active ? "" : undefined}>
      <defs>
        <Hatch id="ind-fin-ply-1" angle={45} gap={6} opacity={0.85} />
        <Hatch id="ind-fin-ply-2" angle={-45} gap={6} opacity={0.6} />
        <pattern id="ind-fin-core" width={12.12} height={21} patternUnits="userSpaceOnUse">
          <path d="M6.06 0 L12.12 3.5 L12.12 10.5 L6.06 14 L0 10.5 L0 3.5 Z M6.06 14 L6.06 21" fill="none" stroke="rgba(244,244,241,0.42)" strokeWidth={0.8} />
        </pattern>
        <clipPath id="ind-fin-clip">
          <path d={FIN} />
        </clipPath>
      </defs>

      {/* The aft body, from the side: two fins in the plane of the sheet, one edge on toward the viewer. */}
      <Title x={165} y={578} anchor="middle">
        Aft body
      </Title>
      <path className="fig-centre fig-fade" d="M165 22 L165 552" style={wait(0)} />
      <path className="fig-line fig-draw" pathLength={1} d="M123 50 L123 452 M207 50 L207 452" style={wait(0.05)} />
      <path className="fig-thin fig-draw" pathLength={1} d="M123 54 C140 42 150 66 165 54 C180 42 190 66 207 54" style={wait(0.2)} />
      <path className="fig-line fig-draw" pathLength={1} d="M123 452 L207 452" style={wait(0.3)} />
      <path className="fig-thin fig-draw" pathLength={1} d="M123 284 L207 284 M123 190 L207 190" style={wait(0.4)} />
      <path className="fig-line fig-draw" pathLength={1} d="M144 452 C144 482 132 502 127 524 L203 524 C198 502 186 482 186 452" style={wait(0.35)} />
      <path className="fig-thin fig-draw" pathLength={1} d="M139 488 L191 488" style={wait(0.5)} />
      {/* A cable raceway up the side of the body, and on each fin the line of its root fitting and its leading-edge cap. */}
      <path className="fig-thin fig-draw" pathLength={1} d="M183 62 L183 276 Q183 280 186 280 Q189 280 189 276 L189 60" style={wait(0.5)} />
      <path className="fig-thin fig-draw" pathLength={1} d="M217 304.2 L217 444.8 M214 311.8 L286 371.1 L286 436.7" style={wait(0.6)} />
      <path className="fig-thin fig-draw" pathLength={1} d="M113 304.2 L113 444.8 M116 311.8 L44 371.1 L44 436.7" style={wait(0.6)} />
      <path className="fig-line fig-draw" pathLength={1} d="M207 296 L292 366 L292 436 L207 446" style={wait(0.25)} />
      <path className="fig-line fig-draw" pathLength={1} d="M123 296 L38 366 L38 436 L123 446" style={wait(0.25)} />
      <path className="fig-solid" d="M165 294 L168 318 L168 440 L165 448 L162 440 L162 318 Z" />
      <path className="fig-line fig-draw" pathLength={1} d="M165 294 L168 318 L168 440 L165 448 L162 440 L162 318 Z" style={wait(0.4)} />

      {/* The ring round the fin that the detail enlarges, and its arrow. */}
      <g className="fig-fade" style={wait(0.7)}>
        <circle className="ind-ring" cx={252} cy={372} r={66} />
        <path className="fig-leader" d="M318 372 L388 372" />
        <path className="ind-arrow" d="M396 372 L386 367.5 L386 376.5 Z" />
        <text className="fig-label ind-label is-accent ind-minor" x={308} y={318}>
          A
        </text>
      </g>

      {/* Detail A: the fin, opened up. */}
      <Title x={420} y={84}>
        Detail A
      </Title>
      <path className="fig-line fig-draw" pathLength={1} d={FIN} style={wait(0.5)} />
      <path className="fig-thin fig-draw" pathLength={1} d={FIN_CLOSEOUTS} style={wait(0.8)} />
      <path className="fig-line fig-draw" pathLength={1} d="M420 160 L406 160 L406 200 L420 200 M420 400 L406 400 L406 440 L420 440" style={wait(0.75)} />
      <g className="fig-fade" style={wait(0.95)}>
        <path d={FIN_CORE} fill="url(#ind-fin-core)" />
        <path className="ind-wash" d={FIN_PLY_1} />
        <path d={FIN_PLY_1} fill="url(#ind-fin-ply-1)" />
        <path className="ind-wash" d={FIN_PLY_2} />
        <path d={FIN_PLY_2} fill="url(#ind-fin-ply-2)" />
        <path className="ind-wash" d={FIN_FITTING} />
        {[180, 250, 320, 390].map((y) => (
          <circle key={y} className="fig-accent" cx={435} cy={y} r={4.5} />
        ))}
      </g>
      <path className="fig-accent fig-draw" pathLength={1} d={FIN_PLY_1} style={wait(0.95)} />
      <path className="fig-accent fig-draw" pathLength={1} d={FIN_PLY_2} style={wait(1.05)} />
      <path className="fig-thin fig-draw" pathLength={1} d={FIN_CORE} style={wait(1.1)} />
      <path className="fig-accent fig-draw" pathLength={1} d={FIN_FITTING} style={wait(1)} />

      {/* The load along the span. */}
      <g>
        <path className="ind-blue-fill fig-fade" d={LOAD_AREA} style={wait(1.3)} />
        <path className="fig-thin fig-draw" pathLength={1} d={`M${LOAD_FROM} ${LOAD_BASE} L${LOAD_FROM + LOAD_SPAN} ${LOAD_BASE}`} style={wait(1.1)} />
        <path className="fig-blue fig-draw" pathLength={1} d={LOAD_CURVE} style={wait(1.2)} />
        <g className="fig-fade" style={wait(1.4)}>
          {LOAD_ARROWS.map((x) => (
            <g key={x}>
              <path className="fig-blue" style={{ strokeWidth: 1 }} d={`M${x} ${LOAD_BASE} L${x} ${r1(loadAt(x) + 7)}`} />
              <path className="ind-blue-arrow" d={`M${x} ${r1(loadAt(x) + 1.5)} L${x - 3} ${r1(loadAt(x) + 8.5)} L${x + 3} ${r1(loadAt(x) + 8.5)} Z`} />
            </g>
          ))}
          <text className="fig-label ind-label is-faint ind-minor" x={640} y={556}>
            Load along
            <tspan x={640} dy="1.2em">
              the span
            </tspan>
          </text>
        </g>
      </g>

      <Callout at={[484, 262]} via={[610, 172]} end={[652, 172]} side="right" lines={["Skin"]} delay={1.2} />
      <Callout at={[584, 352]} end={[652, 352]} side="right" lines={["Core"]} delay={1.3} />
      <Callout at={[435, 428]} via={[384, 500]} end={[372, 500]} side="left" lines={["Root", "fitting"]} delay={1.4} />
    </svg>
  );
}
