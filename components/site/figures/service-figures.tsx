"use client";

import { useEffect, useId, useRef, useState, type CSSProperties, type RefObject } from "react";
import { Hatch } from "./hatch";
import { useInView } from "./use-in-view";
import "./figures.css";
import "./service-figures.css";

/* The three drawings of the services section (ADR-0228), one per service: a stepped repair in plan with its section, a wing box
 * opened to show what a repair has to carry, and an ultrasonic scan with the trace behind it. Each draws itself in the first
 * time it is seen and then, where it helps say what the service is, keeps a quiet loop while it is in the window. With no
 * script or no motion every figure is whole. */

type Point = [number, number];

const delay = (seconds: number) => ({ "--d": seconds }) as CSSProperties;
const round = (value: number) => Math.round(value * 10) / 10;
const path = (points: Point[], close = true) => `M${points.map((point) => point.join(",")).join("L")}${close ? "Z" : ""}`;
/** A filled arrowhead with its tip at (x, y), pointing along `angle` (degrees, clockwise from the x axis as the screen runs). */
function head(x: number, y: number, angle: number, size = 9): string {
  const a = (angle * Math.PI) / 180;
  const back = (turn: number): Point => [round(x - size * Math.cos(a + turn)), round(y - size * Math.sin(a + turn))];
  return path([[x, y], back(0.36), back(-0.36)]);
}

/** A service figure's root: seen once for the draw-in, and sized so its labels stay readable. A figure is drawn on an 800-wide
 * sheet and scales with its plate, so `--k` (sheet units per screen pixel) lets the labels hold their size on a phone, where
 * `data-compact` also drops the secondary ones. */
function useFigure(): [RefObject<SVGSVGElement | null>, boolean] {
  const [ref, seen] = useInView<SVGSVGElement>({ once: true });
  useEffect(() => {
    const svg = ref.current;
    if (!svg) return;
    const fit = () => {
      const width = svg.getBoundingClientRect().width;
      if (!width) return;
      svg.style.setProperty("--k", (800 / width).toFixed(3));
      svg.toggleAttribute("data-compact", width < 470);
    };
    fit();
    const watch = new ResizeObserver(fit);
    watch.observe(svg);
    return () => watch.disconnect();
  }, [ref]);
  return [ref, seen];
}

/** Whether the figure is in the window now, for a loop that should rest when it is not. */
function useLive(ref: RefObject<Element | null>) {
  const [live, setLive] = useState(false);
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    const watch = new IntersectionObserver(([entry]) => setLive(entry.isIntersecting), { threshold: 0.1 });
    watch.observe(element);
    return () => watch.disconnect();
  }, [ref]);
  return live;
}

/* ------------------------------------------------------------------ Fig. 03: the stepped repair, in plan */

const PLAN = { cx: 320, cy: 226, cover: 176, radii: [150, 120, 90, 60], angles: [0, 45, 90, -45] } as const;
const STRIP = { left: 96, right: 544, top: 458, ply: 11, plies: 8 } as const;
const circle = (r: number) => `M${PLAN.cx - r},${PLAN.cy}a${r},${r} 0 1 0 ${2 * r},0a${r},${r} 0 1 0 ${-2 * r},0Z`;
const angleLabel = (angle: number) => `${angle === 45 ? "+" : angle < 0 ? "−" : ""}${Math.abs(angle)}°`;

/** The schedule beside the plan: one row per ply, each tied to its ring at the height the row is written. */
const SCHEDULE = [
  { name: "Cover ply", angle: "", r: (PLAN.cover + PLAN.radii[0]) / 2 },
  ...PLAN.angles.map((angle, index) => ({
    name: `Ply ${index + 1}`,
    angle: angleLabel(angle),
    r: index < 3 ? (PLAN.radii[index] + PLAN.radii[index + 1]) / 2 : 34,
  })),
].map((row, index) => {
  const y = 70 + index * 34;
  return { ...row, y, x: round(PLAN.cx + Math.sqrt(row.r ** 2 - (PLAN.cy - y) ** 2)) };
});

/** The same repair cut on A-A: the staircase the rings are the top view of. */
const STAIR = (() => {
  const { cx, radii } = PLAN;
  const { top, ply } = STRIP;
  const down: Point[] = [];
  radii.forEach((r, index) => {
    down.push([cx - r, top + ply * index], [cx - r, top + ply * (index + 1)]);
  });
  const up = down.map(([x, y]): Point => [2 * cx - x, y]).reverse();
  return [...down, ...up];
})();

export function StepPatchPlan() {
  const [ref, seen] = useFigure();
  const live = useLive(ref);
  const id = `plan${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  const { cx, cy, cover, radii, angles } = PLAN;
  const { left, right, top, ply, plies } = STRIP;
  const bottom = top + ply * plies;
  const breakLine = (x: number) => path([[x, top - 8], [x, top + 30], [x - 7, top + 38], [x + 7, top + 50], [x, top + 58], [x, bottom + 8]], false);
  return (
    <svg
      ref={ref}
      className="an-fig svc-fig svc-plan"
      viewBox="0 0 800 600"
      role="img"
      aria-label="A stepped repair in plan view: four concentric rings, one per ply, each hatched in its ply's direction, with the section through them below"
      data-on={seen ? "" : undefined}
      data-live={live ? "" : undefined}
    >
      <defs>
        <Hatch id={`${id}-skin`} angle={0} gap={8} color="#f4f4f1" opacity={0.11} />
        {angles.map((angle, index) => (
          <Hatch key={angle + index} id={`${id}-${index}`} angle={angle} gap={8} opacity={1} />
        ))}
      </defs>

      {/* The parent laminate: its surface ply runs at 0°. */}
      <path className="fig-fade" style={delay(0)} d={`M104,38H536V414H104Z${circle(cover)}`} fill={`url(#${id}-skin)`} fillRule="evenodd" />
      <rect className="fig-ghost fig-draw" pathLength={1} style={delay(0)} x="104" y="38" width="432" height="376" />
      <g className="fig-fade" style={delay(0.3)}>
        <path className="svc-ink" d="M124,70H172" />
        <path className="svc-head" d={head(178, 70, 0, 9)} />
        <text className="fig-label svc-halo" x="188" y="74">
          0°
        </text>
      </g>

      {/* The rings: each is one ply of the patch, hatched the way its fibres run. */}
      {angles.map((angle, index) => (
        <g key={angle + index} className="fig-fade" style={delay(0.55 + index * 0.2)}>
          <path className="svc-ply" style={{ "--i": index } as CSSProperties} d={circle(radii[index]) + (index < 3 ? circle(radii[index + 1]) : "")} fill={`url(#${id}-${index})`} fillRule="evenodd" />
        </g>
      ))}
      <circle className="fig-hidden fig-fade" style={delay(0.2)} cx={cx} cy={cy} r={cover} />
      {radii.map((r, index) => (
        <circle key={r} className={`${index ? "fig-thin" : "fig-line"} fig-draw`} pathLength={1} style={delay(0.15 + index * 0.14)} cx={cx} cy={cy} r={r} />
      ))}

      {/* The cutting plane A-A. */}
      <g className="fig-fade" style={delay(1)}>
        <path className="fig-centre" d={`M84,${cy}H556`} />
        <path className="svc-ink svc-heavy" d={`M84,${cy}H106M534,${cy}H556`} />
        <path className="svc-ink" d={`M84,${cy}V${cy + 26}M556,${cy}V${cy + 26}`} />
        <path className="svc-head" d={head(84, cy + 32, 90, 9) + head(556, cy + 32, 90, 9)} />
        <text className="fig-label" x="84" y={cy + 40} textAnchor="middle" dominantBaseline="hanging">
          A
        </text>
        <text className="fig-label" x="556" y={cy + 40} textAnchor="middle" dominantBaseline="hanging">
          A
        </text>
      </g>

      {/* The patch schedule. */}
      <text className="fig-label is-faint svc-wide fig-fade" style={delay(1.2)} x="590" y="40">
        Patch schedule
      </text>
      {SCHEDULE.map((row, index) => (
        <g key={row.name} className="fig-fade" style={delay(1.25 + index * 0.12)}>
          <path className="svc-under" d={`M${row.x},${row.y}H580`} />
          <path className="svc-ink svc-fine" d={`M${row.x},${row.y}H580`} />
          <circle className="fig-dot" cx={row.x} cy={row.y} r="2.6" />
          <text className={`fig-label${index ? " svc-row" : ""}`} style={{ "--i": index - 1 } as CSSProperties} x="590" y={row.y + 4}>
            <tspan>{row.name}</tspan>
            {row.angle ? (
              <tspan className="svc-green" dx="0.9em">
                {row.angle}
              </tspan>
            ) : null}
          </text>
        </g>
      ))}
      <g className="fig-fade svc-wide" style={delay(1.9)}>
        <path className="svc-ink svc-fine" d="M486,366H560" />
        <circle className="fig-dot" cx="486" cy="366" r="2.6" />
        <text className="fig-label svc-halo" x="570" y="370">
          Parent laminate
        </text>
      </g>

      {/* Projected down: the section on A-A, where each ring is a ledge. */}
      <g className="fig-fade" style={delay(1.5)}>
        {radii.map((r) => (
          <path key={r} className="fig-hidden svc-fine" d={`M${cx - r},420V${top - 14}M${cx + r},420V${top - 14}`} />
        ))}
        <path className="svc-ink svc-fine" d={`M${cx + radii[1]},431H${cx + radii[0]}M${cx + radii[1] - 4},435l8,-8M${cx + radii[0] - 4},435l8,-8`} />
        <text className="fig-label" x={cx + radii[0] + 12} y="435">
          <tspan>L</tspan>
          <tspan className="svc-wide svc-dim" dx="0.9em">
            Step length
          </tspan>
        </text>
      </g>
      <g>
        {Array.from({ length: plies - 1 }, (_, index) => {
          const y = top + ply * (index + 1);
          const hole = index < 3 ? radii[index + 1] : index === 3 ? radii[3] : 0;
          const edge = index < 4 ? radii[index] : 0;
          return (
            <g key={y} className="fig-fade" style={delay(1.7)}>
              {hole ? <path className="fig-thin" d={`M${left},${y}H${cx - edge}M${cx + edge},${y}H${right}`} /> : <path className="fig-thin" d={`M${left},${y}H${right}`} />}
              {index < 3 ? <path className="svc-patch-ply" d={`M${cx - hole},${y}H${cx + hole}`} /> : null}
            </g>
          );
        })}
        <path className="fig-fill fig-fade" style={delay(2.1)} d={path(STAIR)} />
        <path className="fig-fill fig-fade" style={delay(2.3)} d={`M${cx - cover},${top - ply}H${cx + cover}V${top}H${cx - cover}Z`} />
        <path className="fig-line fig-draw" pathLength={1} style={delay(1.6)} d={`M${left},${top}H${cx - radii[0]}M${cx + radii[0]},${top}H${right}`} />
        <path className="fig-line fig-draw" pathLength={1} style={delay(1.6)} d={`M${left},${bottom}H${right}`} />
        <path className="fig-line fig-fade" style={delay(1.6)} d={breakLine(left) + breakLine(right)} />
        <path className="fig-accent fig-draw" pathLength={1} style={delay(2)} d={path(STAIR, false)} />
        <path className="fig-accent svc-fine fig-draw" pathLength={1} style={delay(2.3)} d={`M${cx - cover},${top}V${top - ply}H${cx + cover}V${top}`} />
      </g>
      <text className="fig-label fig-fade" style={delay(1.8)} x={left} y="574">
        Section A–A
      </text>
      <g className="fig-fade" style={delay(2.4)}>
        <path className="svc-under" d={`M${cx + 105},${top + ply * 2}V566H${cx + 120}`} />
        <path className="fig-leader" d={`M${cx + 105},${top + ply * 2}V566H${cx + 120}`} />
        <circle className="fig-dot" cx={cx + 105} cy={top + ply * 2} r="2.6" />
        <text className="fig-label is-accent" x={cx + 128} y="570">
          Adhesive film
        </text>
      </g>
    </svg>
  );
}

/* ------------------------------------------------------------------ Fig. 04: the wing box */

/** The box, in its own inches: span from root to tip, chord between the spars, depth between the skins. It is drawn in a true
 * parallel projection (turned `TURN` about the vertical, seen from `RISE` above), so every line of it is where it would be. */
const BOX = { span: 620, ribs: [124, 248, 372, 496], root: 236, tip: 150, rootDepth: 58, tipDepth: 34, sweep: 0.2, cut: 292 } as const;
const VIEW = { x: 148, y: 492, scale: 1.1, turn: (-24 * Math.PI) / 180, rise: (34 * Math.PI) / 180 } as const;
const chordAt = (s: number) => BOX.root + ((BOX.tip - BOX.root) * s) / BOX.span;
const depthAt = (s: number) => BOX.rootDepth + ((BOX.tipDepth - BOX.rootDepth) * s) / BOX.span;
/** A point of the box on the sheet, from its span station, its distance aft of the root's front spar and its height. */
function sheet(s: number, c: number, z: number): Point {
  const x = s * Math.cos(VIEW.turn) + c * Math.sin(VIEW.turn);
  const away = -s * Math.sin(VIEW.turn) + c * Math.cos(VIEW.turn);
  const y = z * Math.cos(VIEW.rise) + away * Math.sin(VIEW.rise);
  return [round(VIEW.x + VIEW.scale * x), round(VIEW.y - VIEW.scale * y)];
}
/** The same, with the chord and the height as fractions of the box at that station: (s, 0, 0) is the front spar's foot,
 * (s, 1, 1) the rear spar's top. */
const box = (s: number, u: number, v: number) => sheet(s, BOX.sweep * s + u * chordAt(s), v * depthAt(s));
/** A rib's web at a station, with its lightening holes. */
function rib(s: number): string {
  const depth = depthAt(s);
  const holes = [0.24, 0.5, 0.76].map((u) => {
    const centre = BOX.sweep * s + u * chordAt(s);
    const r = depth * 0.29;
    return path(Array.from({ length: 28 }, (_, index) => sheet(s, centre + r * Math.cos((index / 28) * 2 * Math.PI), depth * 0.5 + r * Math.sin((index / 28) * 2 * Math.PI))));
  });
  return path([box(s, 0, 0), box(s, 1, 0), box(s, 1, 1), box(s, 0, 1)]) + holes.join("");
}
/** A circle lying on the upper skin, as the sheet shows it. */
function onSkin(s: number, u: number, r: number): string {
  const centre = BOX.sweep * s + u * chordAt(s);
  return path(Array.from({ length: 40 }, (_, index) => sheet(s + r * Math.cos((index / 40) * 2 * Math.PI), centre + r * Math.sin((index / 40) * 2 * Math.PI), depthAt(s))));
}
const WING = (() => {
  const { span, ribs, cut } = BOX;
  const stringers = [0.2, 0.4, 0.6, 0.8];
  const inside = cut + 62;
  // Where the upper skin is broken away: an uneven edge across the chord.
  const jag = [0, 7, -4, 6, -7, 3, -5, 8, -3, 5, -6, 4, 0].map((ds, index, all) => box(cut + ds, index / (all.length - 1), 1));
  const zone: Point[] = [box(ribs[2], 0, 1), box(ribs[3], 0, 1), box(ribs[3], 1, 1), box(ribs[2], 1, 1)];
  const patch = { s: (ribs[2] + ribs[3]) / 2, u: 0.5 };
  const lift = Array.from({ length: 11 }, (_, index) => {
    const s = 16 + index * 60;
    const [x, y] = box(s, 1, 1);
    const height = 96 * Math.sqrt(1 - (s / (span * 1.04)) ** 2);
    return { x, from: round(y - 12), to: round(y - 12 - height) };
  });
  return {
    floor: path([box(0, 0, 0), box(inside, 0, 0), box(inside, 1, 0), box(0, 1, 0)]),
    floorStringers: stringers.map((u) => path([box(0, u, 0), box(inside, u, 0)], false)).join(""),
    rearSpar: path([box(0, 1, 0), box(inside, 1, 0), box(inside, 1, 1), box(0, 1, 1)]),
    openRibs: [ribs[1], ribs[0]].map(rib),
    skin: path([...jag, box(span, 1, 1), box(span, 0, 1)]),
    skinStringers: stringers.map((u) => path([box(cut + 14, u, 1), box(span, u, 1)], false)).join(""),
    hiddenRibs: [ribs[2], ribs[3]].map((s) => path([box(s, 0, 1), box(s, 1, 1)], false)).join(""),
    frontSpar: path([box(0, 0, 0), box(span, 0, 0), box(span, 0, 1), box(0, 0, 1)]),
    stiffeners: ribs.map((s) => path([box(s, 0, 0), box(s, 0, 1)], false)).join(""),
    rootRib: rib(0),
    zone: path(zone),
    steps: [42, 30, 18].map((r) => onSkin(patch.s, patch.u, r)),
    patchAt: box(patch.s, patch.u, 1),
    lift,
    envelope: path(lift.map((arrow): Point => [arrow.x, arrow.to]), false),
  };
})();
/** Where the callouts land. */
const MARK = {
  rib: box(BOX.ribs[0], 0.63, 0.74),
  stringer: box(196, 0.8, 0),
  spar: box(262, 0, 0.5),
  skin: box(590, 0.55, 1),
  zone: box(470, 0.16, 1),
};

export function WingFigure() {
  const [ref, seen] = useFigure();
  const live = useLive(ref);
  return (
    <svg
      ref={ref}
      className="an-fig svc-fig svc-wing"
      viewBox="0 0 800 600"
      role="img"
      aria-label="A wing box with its upper skin cut away at the root to show the spars, ribs and stringers; one skin panel between two ribs is marked for repair, under the air load the wing carries"
      data-on={seen ? "" : undefined}
      data-live={live ? "" : undefined}
    >
      {/* Inside the opened bays: the lower skin and its stringers, the rear spar, two ribs. */}
      <g className="fig-fade" style={delay(0.9)}>
        <path className="fig-solid" d={WING.floor} />
        <path className="fig-thin" d={WING.floorStringers} />
        <path className="fig-solid fig-thin" d={WING.rearSpar} />
      </g>
      {WING.openRibs.map((d, index) => (
        <path key={d} className="svc-face fig-line fig-draw" pathLength={1} style={delay(0.8 + index * 0.15)} d={d} fillRule="evenodd" />
      ))}

      {/* The upper skin from the break outward, with what lies under it. */}
      <path className="svc-face fig-line fig-draw" pathLength={1} style={delay(0.35)} d={WING.skin} />
      <g className="fig-fade" style={delay(1.1)}>
        <path className="fig-ghost" d={WING.skinStringers} />
        <path className="fig-hidden" d={WING.hiddenRibs} />
      </g>

      {/* The panel in question, and the stepped patch on it. */}
      <g className="fig-fade" style={delay(1.5)}>
        <path className="fig-fill" d={WING.zone} />
        <path className="fig-accent svc-fine" d={WING.zone} />
      </g>
      {WING.steps.map((d, index) => (
        <path key={d} className={`fig-accent fig-draw${index ? " svc-fine" : ""}`} pathLength={1} style={delay(1.75 + index * 0.14)} d={d} />
      ))}
      <path className="svc-flaw fig-fade" style={delay(2.1)} d={`M${WING.patchAt[0] - 7},${WING.patchAt[1] + 2}l5,-4l3,3l6,-4`} />

      {/* Nearest the eye: the front spar and the root rib. */}
      <path className="svc-face fig-line fig-draw" pathLength={1} style={delay(0)} d={WING.frontSpar} />
      <path className="fig-thin fig-fade" style={delay(0.7)} d={WING.stiffeners} />
      <path className="svc-face fig-line fig-draw" pathLength={1} style={delay(0.2)} d={WING.rootRib} fillRule="evenodd" />

      {/* What it has to carry. */}
      <g className="fig-fade" style={delay(2.2)}>
        <path className="fig-blue svc-fine svc-dash" d={WING.envelope} />
        {WING.lift.map((arrow, index) => (
          <g key={arrow.x} className="svc-lift" style={{ "--i": index } as CSSProperties}>
            <path className="fig-blue svc-fine" d={`M${arrow.x},${arrow.from}V${arrow.to + 6}`} />
            <path className="svc-head is-blue" d={head(arrow.x, arrow.to, -90, 8)} />
          </g>
        ))}
        <text className="fig-label is-blue" x={WING.lift[WING.lift.length - 1].x + 14} y={WING.lift[WING.lift.length - 1].to + 4}>
          Air load
        </text>
      </g>

      {/* Callouts. */}
      <g className="fig-fade" style={delay(2.5)}>
        <Callout at={MARK.rib} base={552} label="Rib" />
        <Callout at={MARK.stringer} base={552} label="Stringer" wide />
        <Callout at={MARK.spar} base={552} label="Front spar" />
        <Callout at={MARK.zone} base={552} label="Repair zone" accent />
        <g className="svc-wide">
          <path className="svc-under" d={`M${MARK.skin[0]},${MARK.skin[1]}H728`} />
          <path className="svc-ink svc-fine" d={`M${MARK.skin[0]},${MARK.skin[1]}H728`} />
          <circle className="svc-dot" cx={MARK.skin[0]} cy={MARK.skin[1]} r="2.6" />
          <text className="fig-label" x="736" y={MARK.skin[1] + 4}>
            Skin
          </text>
        </g>
      </g>
    </svg>
  );
}

/** A callout: a dot on what it names, a line straight down to the words on the base line. */
function Callout({ at, base, label, accent, wide }: { at: Point; base: number; label: string; accent?: boolean; wide?: boolean }) {
  const line = `M${at[0]},${at[1]}V${base - 16}`;
  return (
    <g className={wide ? "svc-wide" : undefined}>
      <path className="svc-under" d={line} />
      <path className={accent ? "fig-leader" : "svc-ink svc-fine"} d={line} />
      <circle className={accent ? "fig-dot" : "svc-dot"} cx={at[0]} cy={at[1]} r="2.6" />
      <text className={`fig-label${accent ? " is-accent" : ""}`} x={at[0] - 3} y={base}>
        {label}
      </text>
    </g>
  );
}

/* ------------------------------------------------------------------ Fig. 05: the scan */

const MAP = { x: 60, y: 64, w: 680, h: 280 } as const;
const FLAW = { cx: 270, cy: 208, rx: 84, ry: 50 } as const;
const SCOPE = { x: 60, y: 404, w: 680, h: 144, zero: 492, front: 152, flaw: 392, back: 632 } as const;
/** The indication's outline: an uneven lobe, longer along the plies than across them. */
const lobe = (t: number) => 1 + 0.17 * Math.cos(2 * t + 0.6) + 0.1 * Math.cos(3 * t - 1.1) + 0.05 * Math.cos(5 * t + 2);
function contour(scale: number, shift = 0): Point[] {
  return Array.from({ length: 72 }, (_, index) => {
    const t = (index / 72) * 2 * Math.PI;
    const r = scale * lobe(t + shift);
    return [round(FLAW.cx + FLAW.rx * r * Math.cos(t)), round(FLAW.cy + FLAW.ry * r * Math.sin(t))];
  });
}
const OUTLINE = contour(1);
const EXTENT = {
  left: Math.min(...OUTLINE.map((point) => point[0])),
  right: Math.max(...OUTLINE.map((point) => point[0])),
  top: Math.min(...OUTLINE.map((point) => point[1])),
  bottom: Math.max(...OUTLINE.map((point) => point[1])),
};
/** How much of the sound the indication sends back with the probe at x on the probe's row: 1 over it, 0 clear of it. */
function echoAt(x: number): number {
  const dx = (x - FLAW.cx) / FLAW.rx;
  const reach = Math.abs(dx) / lobe(dx < 0 ? Math.PI : 0);
  const t = Math.min(1, Math.max(0, (1.06 - reach) / 0.34));
  return t * t * (3 - 2 * t);
}
/** The A-scan: the front wall, the indication (when the probe is over it) and the back wall, which the indication shadows.
 * The two later echoes come off a boundary into air, so they arrive turned over. */
function trace(echo: number, time = 0): string {
  const burst = (x: number, at: number, width: number, pitch: number) => Math.exp(-(((x - at) / width) ** 2) / 2) * Math.cos((x - at) * pitch);
  const points: string[] = [];
  for (let index = 0; index <= 340; index++) {
    const x = SCOPE.x + (SCOPE.w * index) / 340;
    const grass = 1.5 * Math.sin(index * 1.7 + time * 5) * Math.sin(index * 0.31 + time * 2.3);
    const y = 44 * burst(x, SCOPE.front, 12, 0.36) - 30 * echo * burst(x, SCOPE.flaw, 10, 0.38) - 34 * (1 - 0.8 * echo) * burst(x, SCOPE.back, 12, 0.36) + grass;
    points.push(`${round(x)},${round(SCOPE.zero - y)}`);
  }
  return `M${points.join("L")}`;
}
const RASTER = Array.from({ length: 23 }, (_, index) => MAP.y + 8 + index * 12);
const HOME = FLAW.cx + 8;
/** The loop, in seconds: fade the last pass, sweep the panel, come back to the indication, hold on it. */
const PASS = { fade: 0.9, sweep: 6.5, back: 1.7, hold: 4.2 } as const;

export function NdeFigure() {
  const [ref, seen] = useFigure();
  const live = useLive(ref);
  const id = `nde${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  const probe = useRef<SVGGElement>(null);
  const reveal = useRef<SVGRectElement>(null);
  const scanned = useRef<SVGGElement>(null);
  const sized = useRef<SVGGElement>(null);
  const wave = useRef<SVGPathElement>(null);
  const found = useRef<SVGGElement>(null);

  // The loop's clock, in seconds. It starts behind zero so the figure can draw itself in first, and it stops while the figure
  // is out of the window, so the scan picks up where it was.
  const clock = useRef(-2.6);
  useEffect(() => {
    if (!seen || !live || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let frame = 0;
    let last = 0;
    const total = PASS.fade + PASS.sweep + PASS.back + PASS.hold;
    // The first pass begins in the hold, where the figure already stands once it has drawn itself in.
    const lead = PASS.fade + PASS.sweep + PASS.back + 1.2;
    const ease = (t: number) => t * t * (3 - 2 * t);
    const tick = (now: number) => {
      frame = requestAnimationFrame(tick);
      if (!last) last = now;
      if (now - last < 30) return;
      clock.current += Math.min(0.1, (now - last) / 1000);
      last = now;
      if (clock.current < 0) return;
      const t = (clock.current + lead) % total;
      let x: number = HOME;
      let shown = 1;
      let width: number = MAP.w;
      if (t < PASS.fade) {
        shown = 1 - t / PASS.fade;
      } else if (t < PASS.fade + PASS.sweep) {
        x = MAP.x + (MAP.w * (t - PASS.fade)) / PASS.sweep;
        width = x - MAP.x;
      } else if (t < PASS.fade + PASS.sweep + PASS.back) {
        x = MAP.x + MAP.w + (HOME - MAP.x - MAP.w) * ease((t - PASS.fade - PASS.sweep) / PASS.back);
      }
      const echo = echoAt(x);
      const sweeping = t >= PASS.fade && t < PASS.fade + PASS.sweep;
      const two = (value: number) => String(Math.round(value * 100) / 100);
      probe.current?.setAttribute("transform", `translate(${round(x - HOME)},0)`);
      probe.current?.setAttribute("opacity", two(t < PASS.fade ? shown : Math.min(1, (t - PASS.fade) / 0.4)));
      reveal.current?.setAttribute("width", String(round(Math.max(0, width))));
      scanned.current?.setAttribute("opacity", two(shown));
      sized.current?.setAttribute("opacity", two(t < PASS.fade ? shown : sweeping ? Math.min(1, Math.max(0, (x - EXTENT.right - 12) / 50)) : 1));
      found.current?.setAttribute("opacity", two(t < PASS.fade ? echo * shown : echo));
      wave.current?.setAttribute("d", trace(t < PASS.fade ? echo * shown : echo, clock.current));
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [seen, live]);

  const outline = path(OUTLINE);
  return (
    <svg
      ref={ref}
      className="an-fig svc-fig svc-nde"
      viewBox="0 0 800 600"
      role="img"
      aria-label="An ultrasonic C-scan of a panel with an indication outlined and sized, above the A-scan trace at the probe: front wall echo, the indication's echo, and a weakened back wall echo"
      data-on={seen ? "" : undefined}
    >
      <defs>
        <clipPath id={`${id}-lobe`}>
          <path d={outline} />
        </clipPath>
        <clipPath id={`${id}-pass`}>
          <rect ref={reveal} x={MAP.x} y={MAP.y - 4} width={MAP.w} height={MAP.h + 8} />
        </clipPath>
      </defs>

      {/* The C-scan: the panel from above, built up line by line as the probe crosses it. */}
      <text className="fig-label fig-fade" style={delay(0.2)} x={MAP.x} y={MAP.y - 18}>
        C-scan
      </text>
      <g className="fig-fade svc-wide" style={delay(0.6)}>
        <text className="fig-label is-faint" x={MAP.x + MAP.w - 44} y={MAP.y - 18} textAnchor="end">
          Scan path
        </text>
        <path className="svc-ink svc-fine" d={`M${MAP.x + MAP.w - 34},${MAP.y - 22}H${MAP.x + MAP.w - 8}`} />
        <path className="svc-head" d={head(MAP.x + MAP.w, MAP.y - 22, 0, 8)} />
      </g>
      <g className="fig-fade" style={delay(0.3)}>
        {RASTER.map((y) => (
          <path key={y} className="svc-raster" d={`M${MAP.x},${y}H${MAP.x + MAP.w}`} />
        ))}
      </g>
      <g ref={scanned} clipPath={`url(#${id}-pass)`}>
        <g className="fig-fade" style={delay(0.5)}>
          {RASTER.map((y) => (
            <path key={y} className="svc-raster is-done" d={`M${MAP.x},${y}H${MAP.x + MAP.w}`} />
          ))}
          <path className="fig-hidden" d={`M604,${MAP.y}V${MAP.y + MAP.h}M624,${MAP.y}V${MAP.y + MAP.h}`} />
        </g>
        <g className="fig-fade" style={delay(1)} clipPath={`url(#${id}-lobe)`}>
          <path className="fig-solid" d={outline} />
          <path className="fig-fill" d={outline} />
          {RASTER.flatMap((y) => [y, y + 6]).map((y) => (
            <path key={y} className="svc-raster is-hit" d={`M${EXTENT.left - 4},${y}H${EXTENT.right + 4}`} />
          ))}
        </g>
        <path className="fig-accent fig-draw" pathLength={1} style={delay(1.1)} d={outline} />
        <path className="svc-teal fig-draw" pathLength={1} style={delay(1.3)} d={path(contour(0.62, 0.3))} />
        <path className="svc-teal fig-draw" pathLength={1} style={delay(1.45)} d={path(contour(0.28, 0.7))} />
      </g>
      <rect className="fig-line fig-draw" pathLength={1} style={delay(0)} x={MAP.x} y={MAP.y} width={MAP.w} height={MAP.h} />

      {/* Sized: its extent along and across, and its name. */}
      <g ref={sized}>
        <g className="fig-fade" style={delay(1.7)}>
          <path className="fig-leader" d={`M${EXTENT.left},${EXTENT.bottom + 20}H${EXTENT.right}M${EXTENT.left},${EXTENT.bottom + 14}v12M${EXTENT.right},${EXTENT.bottom + 14}v12`} />
          <path className="fig-leader" d={`M${EXTENT.left - 20},${EXTENT.top}V${EXTENT.bottom}M${EXTENT.left - 26},${EXTENT.top}h12M${EXTENT.left - 26},${EXTENT.bottom}h12`} />
          <text className="fig-label is-accent svc-halo svc-wide" x={(EXTENT.left + EXTENT.right) / 2} y={EXTENT.bottom + 44} textAnchor="middle">
            L
          </text>
          <text className="fig-label is-accent svc-halo svc-wide" x={EXTENT.left - 34} y={(EXTENT.top + EXTENT.bottom) / 2 + 4} textAnchor="end">
            W
          </text>
          <path className="svc-under" d={`M${EXTENT.right - 22},${EXTENT.top + 14}L${EXTENT.right + 22},${EXTENT.top - 30}H${EXTENT.right + 40}`} />
          <path className="fig-leader" d={`M${EXTENT.right - 22},${EXTENT.top + 14}L${EXTENT.right + 22},${EXTENT.top - 30}H${EXTENT.right + 40}`} />
          <circle className="fig-dot" cx={EXTENT.right - 22} cy={EXTENT.top + 14} r="2.6" />
          <text className="fig-label is-accent svc-halo" x={EXTENT.right + 50} y={EXTENT.top - 26}>
            Indication
          </text>
        </g>
      </g>

      {/* The probe, and the line that ties the trace below to where it stands. */}
      <g ref={probe}>
        <g className="fig-fade" style={delay(1.9)}>
          <path className="svc-scan" d={`M${HOME},${MAP.y - 10}V${MAP.y + MAP.h + 8}`} />
          <path className="fig-leader svc-dash" d={`M${HOME},${MAP.y + MAP.h + 8}V${SCOPE.y}`} />
          <rect className="svc-probe" x={HOME - 7} y={MAP.y - 16} width="14" height="7" />
          <circle className="fig-dot" cx={HOME} cy={FLAW.cy} r="3.4" />
          <path className="svc-head is-green" d={head(HOME, SCOPE.y, 90, 7)} />
        </g>
      </g>

      {/* The A-scan at the probe: what comes back, against depth. */}
      <text className="fig-label fig-fade" style={delay(1.6)} x={SCOPE.x} y={SCOPE.y - 16}>
        A-scan
      </text>
      <g className="fig-fade" style={delay(1.5)}>
        <rect className="fig-ghost" x={SCOPE.x} y={SCOPE.y} width={SCOPE.w} height={SCOPE.h} />
        <path className="fig-ghost" d={`M${SCOPE.x},${SCOPE.zero}H${SCOPE.x + SCOPE.w}`} />
        <path className="fig-thin" d={Array.from({ length: 9 }, (_, index) => `M${SCOPE.x + 68 * (index + 1)},${SCOPE.y + SCOPE.h}v-6`).join("")} />
        <path className="fig-leader" d={`M${SCOPE.flaw - 44},${SCOPE.zero - 17}H${SCOPE.flaw + 44}M${SCOPE.flaw - 44},${SCOPE.zero - 21}v8M${SCOPE.flaw + 44},${SCOPE.zero - 21}v8`} />
        <text className="fig-label is-faint svc-wide" x={SCOPE.flaw + 52} y={SCOPE.zero - 13}>
          Gate
        </text>
        <text className="fig-label is-faint svc-wide" x={SCOPE.x + SCOPE.w} y={SCOPE.y + SCOPE.h + 24} textAnchor="end">
          Depth →
        </text>
      </g>
      <path ref={wave} className="svc-wave fig-draw" pathLength={1} style={delay(1.8)} d={trace(echoAt(HOME))} />
      <g className="fig-fade" style={delay(2.2)}>
        <text className="fig-label" x={SCOPE.front} y={SCOPE.y + 28} textAnchor="middle">
          Front wall
        </text>
        <text className="fig-label" x={SCOPE.back} y={SCOPE.y + 28} textAnchor="middle">
          Back wall
        </text>
        <g ref={found}>
          <text className="fig-label is-accent" x={SCOPE.flaw} y={SCOPE.y + 28} textAnchor="middle">
            Indication
          </text>
        </g>
      </g>
    </svg>
  );
}
