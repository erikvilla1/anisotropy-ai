import type { EdgeHold, ReadingPicture } from "@/lib/reading";

const BOX = { w: 340, h: 264 };
const PAD = { left: 52, right: 40, top: 40, bottom: 48 };
/** The most plies drawn as strips with their angles beside them; a thicker stack is said in words on its row. */
const MOST_STRIPS = 24;

/** The plate as read (ADR-0233), seen from the top: its two sides on the statement's own x and y, how each edge is held, where 0° runs
 * and the plies' angles against it, and what loads it. Drawn to the plate's own proportions, no thinner than a fifth of its length. */
export function PlatePicture({ picture }: { picture: ReadingPicture }) {
  const room = { w: BOX.w - PAD.left - PAD.right, h: BOX.h - PAD.top - PAD.bottom };
  const ratio = Math.min(5, Math.max(0.2, picture.ratio));
  const w = Math.min(room.w, room.h * ratio);
  const h = w / ratio;
  const x0 = PAD.left + (room.w - w) / 2;
  const y0 = PAD.top + (room.h - h) / 2;
  const [cx, cy] = [x0 + w / 2, y0 + h / 2];
  const pressed = picture.loads.some((l) => l.quantity === "pressure");
  const pulls = (["x", "y"] as const).filter((axis) => picture.loads.some((l) => l.on === "edges" && l.component === axis));
  const pushed = (axis: string) => picture.loads.some((l) => l.on === "edges" && l.component === axis && l.sense === "compression");
  const sheared = picture.loads.some((l) => l.on === "edges" && l.component === "xy");
  const angles = [...new Set(picture.plies)].slice(0, 6);
  const long = Math.min(w, h) * 0.32;
  /** A direction in the drawing for an angle counted from 0°, which runs along x, or along y; the drawing's y points down. */
  const turned = (angle: number) => {
    const a = ((picture.zero === "y" ? 90 : 0) + (picture.clockwise ? -angle : angle)) * Math.PI / 180;
    return { x: Math.cos(a), y: -Math.sin(a) };
  };
  const zero = turned(0);
  return (
    <figure className="rd-picture" data-testid="reading-picture" data-zero={picture.zero ?? "open"}>
      <svg viewBox={`0 0 ${BOX.w} ${BOX.h}`} role="img" aria-label={`Plate ${picture.x} along x by ${picture.y} along y${picture.zero ? `, 0° along ${picture.zero}` : ""}`}>
        <defs>
          <marker id="rd-tip" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L8 4 L0 8 Z" fill="context-stroke" /></marker>
          <pattern id="rd-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="6" className="rd-hatch" /></pattern>
        </defs>
        <rect x={x0} y={y0} width={w} height={h} className="rd-plate" data-pressed={pressed || undefined} />
        {picture.zero ? angles.map((a) => { const d = turned(Number(a)); return Number(a) === 0 ? null
          : <line key={a} x1={cx - d.x * long} y1={cy - d.y * long} x2={cx + d.x * long} y2={cy + d.y * long} className="rd-fibre" />; }) : null}
        {picture.hole ? <circle cx={cx} cy={cy} r={Math.min(w, h) * 0.12} className="rd-hole" /> : null}
        {picture.zero ? <>
          <line x1={cx - zero.x * long} y1={cy - zero.y * long} x2={cx + zero.x * long} y2={cy + zero.y * long} className="rd-zero" markerEnd="url(#rd-tip)" />
          <text x={cx + zero.x * (long + 14)} y={cy + zero.y * (long + 12) + 4} className="rd-zero-t" textAnchor="middle">0°</text>
        </> : null}
        <Edge hold={picture.edges.y_high} x={x0} y={y0 - 9} w={w} h={9} side={[x0, y0, x0 + w, y0]} />
        <Edge hold={picture.edges.y_low} x={x0} y={y0 + h} w={w} h={9} side={[x0, y0 + h, x0 + w, y0 + h]} />
        <Edge hold={picture.edges.x_low} x={x0 - 9} y={y0} w={9} h={h} side={[x0, y0, x0, y0 + h]} />
        <Edge hold={picture.edges.x_high} x={x0 + w} y={y0} w={9} h={h} side={[x0 + w, y0, x0 + w, y0 + h]} />
        {pulls.map((axis) => {
          const ends = axis === "x" ? [[x0 - 13, cy, -1, 0], [x0 + w + 13, cy, 1, 0]] : [[cx, y0 - 13, 0, -1], [cx, y0 + h + 13, 0, 1]];
          return ends.map(([x, y, dx, dy]) => (
            <line key={`${axis}${dx}${dy}`} x1={x} y1={y} x2={x + dx * 22} y2={y + dy * 22} className="rd-load" {...(pushed(axis) ? { markerStart: "url(#rd-tip)" } : { markerEnd: "url(#rd-tip)" })} />));
        })}
        {sheared ? [[x0 + w * 0.3, y0 - 14, x0 + w * 0.7, y0 - 14], [x0 + w * 0.7, y0 + h + 14, x0 + w * 0.3, y0 + h + 14], [x0 + w + 14, y0 + h * 0.7, x0 + w + 14, y0 + h * 0.3], [x0 - 14, y0 + h * 0.3, x0 - 14, y0 + h * 0.7]]
          .map(([x1, y1, x2, y2]) => <line key={`${x1}${y1}`} x1={x1} y1={y1} x2={x2} y2={y2} className="rd-load" markerEnd="url(#rd-tip)" />) : null}
        <text x={cx} y={BOX.h - 6} className="rd-size" textAnchor="middle">x: {picture.x}</text>
        <text x={14} y={cy} className="rd-size" textAnchor="middle" transform={`rotate(-90 14 ${cy})`}>y: {picture.y}</text>
      </svg>
      <figcaption>
        <Key hold="open" words="edges not said yet" of={picture} /><Key hold="supported" words="simply supported" of={picture} /><Key hold="clamped" words="clamped" of={picture} /><Key hold="guided" words="held in the plane" of={picture} /><Key hold="free" words="free" of={picture} />
        {pressed ? <span><i data-kind="pressed" /> pressure on the face</span> : null}
      </figcaption>
      {picture.plies.length && picture.plies.length <= MOST_STRIPS ? <Stack plies={picture.plies} /> : null}
    </figure>
  );
}

/** The plies through the thickness, the top one first, as they lie: each with its angle, a 0° ply bright. */
function Stack({ plies }: { plies: string[] }) {
  return (
    <div className="rd-stack" data-testid="reading-stack" data-many={plies.length > 12 || undefined}>
      <span>Top face</span>
      <ol reversed>{[...plies].reverse().map((angle, i) => <li key={i} data-zero={Number(angle) === 0 || undefined}><b>{plies.length - i}</b><i /><em>{angle}°</em></li>)}</ol>
      <span>Bottom face</span>
    </div>
  );
}

function Edge({ hold, x, y, w, h, side: [x1, y1, x2, y2] }: { hold: EdgeHold; x: number; y: number; w: number; h: number; side: [number, number, number, number] }) {
  return <g data-hold={hold}>
    {hold === "clamped" ? <rect x={x} y={y} width={w} height={h} fill="url(#rd-hatch)" /> : null}
    <line x1={x1} y1={y1} x2={x2} y2={y2} className="rd-edge" />
  </g>;
}

function Key({ hold, words, of }: { hold: EdgeHold; words: string; of: ReadingPicture }) {
  return Object.values(of.edges).includes(hold) ? <span><i data-kind={hold} /> {words}</span> : null;
}
