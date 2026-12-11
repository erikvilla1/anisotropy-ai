"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useThree, type ThreeEvent } from "@react-three/fiber";
import { Check, ChevronDown, Grid3x3 } from "lucide-react";
import * as THREE from "three";
import { BANDS, displays, NO_VALUE, PLAIN, stripCoordinates, ticks, topNote, type Display, type PartField, type Scale } from "@/lib/part-field";

/** The part's result field in 3D (ADR-0223): the solved mesh, each element coloured in twelve bands by what is shown, its edges, and the
 * controls and legend over the view. The values are the field's; every number printed is the answer's (`lib/part-field.ts`). */

const MESH_EDGE = "#101114";
/** The colour strip a vertex's place is read on: the grey of no value (the plain mesh's tone when nothing is shown), then the twelve bands, each a texel read as it is (no blending),
 * so a value between two nodes falls in one band or the next, as a contour plot's bands do. */
function strip(plain: boolean): THREE.DataTexture {
  const colours = [plain ? PLAIN : NO_VALUE, ...BANDS];
  const data = new Uint8Array(4 * colours.length);
  colours.forEach((hex, i) => {
    const c = new THREE.Color(hex);
    data.set([Math.round(c.r * 255), Math.round(c.g * 255), Math.round(c.b * 255), 255], 4 * i);
  });
  const texture = new THREE.DataTexture(data, colours.length, 1, THREE.RGBAFormat);
  texture.magFilter = THREE.NearestFilter;
  texture.minFilter = THREE.NearestFilter;
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.needsUpdate = true;
  return texture;
}

export type Probe = { element: number; point: [number, number, number]; x: number; y: number };

/** The solved mesh, four drawn corners an element so an element can hold one colour, coloured on the strip by what is shown, with its
 * edges when asked. Point at an element for its values; click it to name its wall. */
export function FieldMesh({ field, display, scale, edges, onProbe, onPick }: {
  field: PartField; display: Display; scale: Scale | null; edges: boolean;
  onProbe: (probe: Probe | null) => void; onPick: (wall: string | null, event: ThreeEvent<MouseEvent>) => void;
}) {
  const geometry = useMemo(() => {
    const count = field.elements.length / 4;
    const positions = new Float32Array(12 * count);
    const index = new Uint32Array(6 * count);
    for (let e = 0; e < count; e++) {
      for (let c = 0; c < 4; c++) {
        const n = field.elements[4 * e + c];
        positions.set(field.nodes.subarray(3 * n, 3 * n + 3), 3 * (4 * e + c));
      }
      index.set([4 * e, 4 * e + 1, 4 * e + 2, 4 * e, 4 * e + 2, 4 * e + 3], 6 * e);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    g.setAttribute("uv", new THREE.BufferAttribute(new Float32Array(8 * count), 2));
    g.setIndex(new THREE.BufferAttribute(index, 1));
    g.computeVertexNormals();
    g.computeBoundingSphere();
    return g;
  }, [field]);
  useEffect(() => () => geometry.dispose(), [geometry]);
  const invalidate = useThree((state) => state.invalidate);
  useEffect(() => { // each vertex's place on the strip for what is shown, then one frame drawn
    const u = stripCoordinates(field, display, scale);
    const uv = geometry.getAttribute("uv") as THREE.BufferAttribute;
    for (let i = 0; i < u.length; i++) uv.setXY(i, u[i], 0.5);
    uv.needsUpdate = true;
    invalidate();
  }, [geometry, field, display, scale, invalidate]);
  const texture = useMemo(() => strip(display === "plain"), [display]);
  useEffect(() => () => texture.dispose(), [texture]);
  const lines = useMemo(() => {
    const count = field.elements.length / 4;
    const points = new Float32Array(24 * count);
    for (let e = 0; e < count; e++) {
      for (let c = 0; c < 4; c++) {
        const a = field.elements[4 * e + c], b = field.elements[4 * e + ((c + 1) % 4)];
        points.set(field.nodes.subarray(3 * a, 3 * a + 3), 24 * e + 6 * c);
        points.set(field.nodes.subarray(3 * b, 3 * b + 3), 24 * e + 6 * c + 3);
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(points, 3));
    const drawn = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: MESH_EDGE, transparent: true, opacity: 0.35 }));
    drawn.raycast = () => null;
    return drawn;
  }, [field]);
  useEffect(() => () => { lines.geometry.dispose(); (lines.material as THREE.Material).dispose(); }, [lines]);
  const probe = (event: ThreeEvent<PointerEvent>) => {
    event.stopPropagation();
    if (event.faceIndex === undefined || event.faceIndex === null) return;
    onProbe({ element: Math.floor(event.faceIndex / 2), point: [event.point.x, event.point.y, event.point.z], x: event.nativeEvent.clientX, y: event.nativeEvent.clientY });
  };
  return (
    <>
      <mesh geometry={geometry} onPointerMove={probe} onPointerOut={() => onProbe(null)}
        onClick={(event) => onPick(event.faceIndex === undefined || event.faceIndex === null ? null : field.walls[field.wallOf[Math.floor(event.faceIndex / 2)]] ?? null, event)}>
        <meshLambertMaterial map={texture} side={THREE.DoubleSide} toneMapped={false} polygonOffset polygonOffsetFactor={1} polygonOffsetUnits={1} />
      </mesh>
      {edges ? <primitive object={lines} /> : null}
    </>
  );
}

/** A pill over the view that opens a short list to pick one from, as the mockup's Display and View. */
function PillMenu<T extends string>({ name, value, items, onPick, testId }: {
  name: string; value: T; items: { id: T; label: string }[]; onPick: (id: T) => void; testId: string;
}) {
  const [open, setOpen] = useState(false);
  const menu = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (event: PointerEvent) => { if (!menu.current?.contains(event.target as Node)) setOpen(false); };
    const key = (event: KeyboardEvent) => { if (event.key === "Escape") { setOpen(false); event.preventDefault(); } };
    document.addEventListener("pointerdown", away); document.addEventListener("keydown", key);
    return () => { document.removeEventListener("pointerdown", away); document.removeEventListener("keydown", key); };
  }, [open]);
  return (
    <div className="part-field-menu" ref={menu}>
      <button type="button" className="part-field-pill" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)} data-testid={testId}>
        <span className="part-field-pill-k">{name}</span> {items.find((item) => item.id === value)?.label ?? ""} <ChevronDown size={13} aria-hidden="true" />
      </button>
      {open ? (
        <div className="part-field-menu-list" role="menu" aria-label={name}>
          {items.map((item) => (
            <button key={item.id} type="button" role="menuitemradio" aria-checked={item.id === value} className="part-field-menu-item" data-pick={item.id}
              onClick={() => { onPick(item.id); setOpen(false); }}>
              <span className="part-field-tick" aria-hidden="true">{item.id === value ? <Check size={13} /> : null}</span>{item.label}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}

/** Where the part is looked at from: the page's own view a little above, or square on from above. */
export type FieldView = "home" | "top";
const VIEWS: { id: FieldView; label: string }[] = [{ id: "home", label: "Iso" }, { id: "top", label: "Top" }];

/** The Display and View menus and the mesh edges' switch over the view, as Abaqus's and the mockup's: what is shown, from what the field
 * holds, and where from; picking a view frames the part again. */
export function FieldControls({ field, display, onDisplay, view, onView, edges, onEdges }: {
  field: PartField; display: Display; onDisplay: (display: Display) => void; view: FieldView; onView: (view: FieldView) => void;
  edges: boolean; onEdges: (edges: boolean) => void;
}) {
  return (
    <div className="part-field-tools" data-testid="part-field-tools">
      <PillMenu name="Display" value={display} items={displays(field)} onPick={onDisplay} testId="part-field-display" />
      <PillMenu name="View" value={view} items={VIEWS} onPick={onView} testId="part-field-view" />
      <button type="button" className="part-field-icon" aria-pressed={edges} aria-label="Mesh edges" title="Mesh edges" onClick={() => onEdges(!edges)}
        data-testid="part-field-edges"><Grid3x3 size={15} aria-hidden="true" /></button>
    </div>
  );
}

/** The twelve bands' legend over the view, highest first, the band edges beside them: its top the answer's own number. */
export function FieldLegend({ field, display, scale }: { field: PartField; display: Display; scale: Scale | null }) {
  if (!scale) return null;
  const values = ticks(scale);
  const note = topNote(field, display);
  return (
    <div className="part-field-legend" data-testid="part-field-legend" data-shows={display} data-top={values[0]}
      aria-label={`${scale.title}${scale.unit ? `, ${scale.unit}` : ""}, from ${values[values.length - 1]} to ${values[0]}`}>
      <div className="part-field-legend-t">{scale.title}{scale.unit ? `, ${scale.unit}` : ""}</div>
      <div className="part-field-legend-b">
        <div className="part-field-legend-sw" aria-hidden="true">{[...BANDS].reverse().map((c) => <i key={c} style={{ background: c }} />)}</div>
        <div className="part-field-legend-v">{values.map((t, i) => <span key={i} style={{ top: i * 12 - 6 }} data-testid={i === 0 ? "part-field-top" : undefined}>{t}</span>)}</div>
      </div>
      {note ? <div className="part-field-legend-n" data-testid="part-field-top-note">{note}</div> : null}
      {display === "used" && field.used && field.used.percent.some((p) => !Number.isFinite(p))
        ? <div className="part-field-legend-n"><i className="part-field-grey" style={{ background: NO_VALUE }} aria-hidden="true" />No strength ratio</div> : null}
    </div>
  );
}
