"use client";

import { memo, useEffect, useMemo, useRef, useState, type RefObject } from "react";
import { Canvas, useThree, type ThreeEvent } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import { BANDS } from "@/lib/part-field";
import {
  GLUE_DRAWN, placing, skinColours, SOLID_PLAIN, solidBox, solidCounts, solidDisplays, solidMarks, solidScale, solidSetupWords, solidSkins,
  solidTicks, thicknessDrawn, type JointSolidView, type SolidDisplay, type SolidLook, type SolidRegion, type SolidSetupLine, type SolidSkin,
} from "@/lib/joint-solid";
import { FitCamera, type FitView } from "@/components/studio/fit-camera";
import { WebGLMissing, webglAvailable } from "@/components/studio/webgl-missing";
import type { JointCheck } from "@/lib/joint";
import { columnPlace, columnWords, jointMarks, nearestColumn, type JointPlace } from "@/lib/joint-links";
import { Drawn, PinSync } from "./model-3d-parts";
import { ModelLabels, ModelLabelsSync } from "./model-labels";
import { useHover, useModelMarks, type HoverStore } from "./model-mark";
import { StageHint, StageMenu, StageToggle, StageTools, ViewButton, type MenuGroup } from "./stage-tools";

const EDGE = "#0c0d10";
/** The part of the view left clear of the menus and the legend over its top left, where the model is framed. */
const FREE = { left: 208, right: 20, top: 84, bottom: 64 }, NARROW_FREE = { left: 12, right: 12, top: 52, bottom: 12 };
const SUPPORT = "#38c6d9", LOAD = "#f5a524", BOND = "#ff4fd8";

/** One part's outer faces, each in its brick's colour, with the mesh's edges over them when asked. */
function Skin({ skin, colours, edges, onAt, onPick }: { skin: SolidSkin; colours: Uint8Array; edges: boolean;
  /** the adhesive's alone: how far along the bond the pointer is, or null once it leaves, and a press there */
  onAt?: (x: number | null) => void; onPick?: (x: number) => void }) {
  const geometry = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(skin.positions, 3));
    g.setIndex(new THREE.BufferAttribute(skin.index, 1));
    g.computeVertexNormals();
    return g;
  }, [skin]);
  useEffect(() => {
    const c = new THREE.Color(), linear = new Float32Array(colours.length);
    for (let i = 0; i < colours.length; i += 3) { c.setRGB(colours[i] / 255, colours[i + 1] / 255, colours[i + 2] / 255, THREE.SRGBColorSpace); linear[i] = c.r; linear[i + 1] = c.g; linear[i + 2] = c.b; }
    geometry.setAttribute("color", new THREE.BufferAttribute(linear, 3));
  }, [geometry, colours]);
  useEffect(() => () => geometry.dispose(), [geometry]);
  const lines = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(skin.edges, 3));
    const drawn = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: EDGE, transparent: true, opacity: 0.55 }));
    drawn.raycast = () => null;
    return drawn;
  }, [skin]);
  useEffect(() => () => { lines.geometry.dispose(); (lines.material as THREE.Material).dispose(); }, [lines]);
  return (
    <>
      <mesh geometry={geometry}
        onPointerMove={(e: ThreeEvent<PointerEvent>) => { e.stopPropagation(); if (onAt && e.pointerType !== "touch") onAt(e.point.x); }} onPointerOut={onAt ? () => onAt(null) : undefined}
        onClick={(e) => { if (e.delta > 4) return; e.stopPropagation(); onPick?.(e.point.x); }}>
        <meshStandardMaterial vertexColors side={THREE.DoubleSide} roughness={0.7} metalness={0.05} polygonOffset polygonOffsetFactor={1} polygonOffsetUnits={1} />
      </mesh>
      {edges ? <primitive object={lines} /> : null}
    </>
  );
}

/** The faces where the adhesive meets an adherend, outlined: where the parts are joined. */
function Bonded({ skin }: { skin: SolidSkin }) {
  const geometry = useMemo(() => {
    const faces = skin.bonded.length / 12;
    const index = new Uint32Array(6 * faces);
    for (let f = 0; f < faces; f++) index.set([4 * f, 4 * f + 1, 4 * f + 2, 4 * f, 4 * f + 2, 4 * f + 3], 6 * f);
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(skin.bonded, 3));
    g.setIndex(new THREE.BufferAttribute(index, 1));
    return g;
  }, [skin]);
  useEffect(() => () => geometry.dispose(), [geometry]);
  return (
    <mesh geometry={geometry} raycast={() => null} renderOrder={3}>
      <meshBasicMaterial color={BOND} side={THREE.DoubleSide} transparent opacity={0.38} depthTest={false} />
    </mesh>
  );
}

/** An arrow from a point along a direction: a shaft and a head. */
function Arrow({ from, dir, length, colour }: { from: [number, number, number]; dir: [number, number, number]; length: number; colour: string }) {
  const turn = useMemo(() => new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(...dir).normalize()), [dir]);
  return (
    <group position={from} quaternion={turn}>
      <mesh position={[0, length * 0.36, 0]} raycast={() => null}><cylinderGeometry args={[length * 0.035, length * 0.035, length * 0.72, 10]} /><meshBasicMaterial color={colour} /></mesh>
      <mesh position={[0, length * 0.86, 0]} raycast={() => null}><coneGeometry args={[length * 0.12, length * 0.28, 14]} /><meshBasicMaterial color={colour} /></mesh>
    </group>
  );
}

/** A support's mark: a cone whose point touches the place held, standing back along a direction. */
function Hold({ at, back, size }: { at: [number, number, number]; back: [number, number, number]; size: number }) {
  const turn = useMemo(() => new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(-back[0], -back[1], -back[2]).normalize()), [back]);
  return (
    <group position={[at[0] + back[0] * size / 2, at[1] + back[1] * size / 2, at[2] + back[2] * size / 2]} quaternion={turn}>
      <mesh raycast={() => null}><coneGeometry args={[size * 0.42, size, 14]} /><meshBasicMaterial color={SUPPORT} /></mesh>
    </group>
  );
}

/** The displays' short names on the tools over the model; the legend says each in full. */
const SHORT: Record<SolidDisplay, string> = { shear: "Shear stress", peel: "Peel stress", equivalent: "Equivalent stress", strain: "Shear strain", axial: "Stress along the joint", materials: "Parts" };

/** The column of bricks the pointer is on, on the model or on the graph: its values beside a dot on the bond. */
function useOn(hover: HoverStore<JointPlace>, report: JointCheck["report"]) { return useHover(hover, (h) => (h ? nearestColumn(report, h.part.x) : null)); }
function HoverPin({ hover, report, label }: { hover: HoverStore<JointPlace>; report: JointCheck["report"]; label: RefObject<HTMLDivElement | null> }) {
  const on = useOn(hover, report), words = on ? columnWords(report, on) : null;
  return <div ref={label} className="ml-hover" aria-hidden="true" hidden={!words} data-testid="joint-hover" data-side="right">{words ? <div><b>{words.head}</b><span>{words.note}</span></div> : null}</div>;
}
function HoverSync({ hover, report, label, place }: { hover: HoverStore<JointPlace>; report: JointCheck["report"]; label: RefObject<HTMLDivElement | null>; place: (x: number) => readonly [number, number, number] | null }) {
  const on = useOn(hover, report), invalidate = useThree((s) => s.invalidate);
  const at = useMemo(() => (on ? place(on.x) : null), [on, place]);
  useEffect(() => { invalidate(); }, [at, invalidate]);
  return <PinSync at={at} label={label} />;
}

export type SolidShown = Record<SolidSetupLine["key"], boolean>;

/** The joint's solid model as it was solved (ADR-0231 amendment 5): the finest mesh's bricks, the adhesive a region of its own, each
 * brick in the band of its mean stress; the parts as built or with the bondline opened; the mesh's edges; and the supports, the load
 * and the bonded faces drawn when asked, each said in words beside the picture. Drag to turn, scroll to zoom. */
export const JointSolid3D = memo(function JointSolid3D({ view, report, names, more = null }: {
  view: JointSolidView;
  report: JointCheck["report"];
  names: { load_in: string; load_out: string };
  /** what the page's stage can show instead, under More */
  more?: MenuGroup | null;
}) {
  const { hover, picked, pick } = useModelMarks<unknown, unknown, JointPlace>();
  const layer = useRef<HTMLDivElement>(null), hoverLabel = useRef<HTMLDivElement>(null);
  const holder = useRef<HTMLDivElement>(null);
  const [webgl, setWebgl] = useState<boolean | null>(null);
  useEffect(() => { setWebgl(webglAvailable()); }, []);
  const displays = useMemo(() => solidDisplays(view), [view]);
  const [asked, setDisplay] = useState<SolidDisplay>("shear");
  const display = displays.some((d) => d.id === asked) ? asked : displays[0].id;
  const [look, setLook] = useState<SolidLook>("apart");
  const [edges, setEdges] = useState(true);
  const [setup, setSetup] = useState<SolidShown>({ supports: true, load: true, bonding: false });
  const [camera, setCamera] = useState<{ view: FitView; n: number }>({ view: "home", n: 0 });
  const [narrow, setNarrow] = useState(false);
  useEffect(() => { setNarrow(window.matchMedia("(max-width: 899px)").matches); }, []);
  const place = useMemo(() => placing(view, look), [view, look]);
  const skins = useMemo(() => solidSkins(view, place), [view, place]);
  const scale = useMemo(() => solidScale(view, display, report.units.stress), [view, display, report.units.stress]);
  const colours = useMemo(() => skins.map((skin) => skinColours(view, skin, display, scale)), [view, skins, display, scale]);
  const marks = useMemo(() => solidMarks(view, place), [view, place]);
  const lines = useMemo(() => solidSetupWords(view, report, names), [view, report, names]);
  const counts = useMemo(() => solidCounts(view), [view]);
  const k = thicknessDrawn(view), pickedAt = picked?.part ?? null;
  const drawn = useMemo(() => jointMarks(view, report, place, k, display, setup, pickedAt), [view, report, place, k, display, setup, pickedAt]);
  const placeOf = useMemo(() => (x: number) => columnPlace(view, place, k, x), [view, place, k]);
  const at = useMemo(() => (x: number | null) => { const on = x === null ? null : nearestColumn(report, x); if (hover.get()?.part.x !== on?.x) hover.set(on ? { part: { x: on.x } } : null); }, [report, hover]);
  const free = narrow ? NARROW_FREE : FREE;
  if (webgl === false) return <WebGLMissing />;
  if (webgl === null) return <div className="studio-scene-loading" role="status">Loading the 3D view…</div>;
  const box = solidBox(view, place);
  const long = box.max[0] - box.min[0], thick = (box.max[2] - box.min[2]) * k;
  const mark = Math.min(Math.max(thick * 0.55, long * 0.018), long * 0.04); // the supports' and the load's marks: seen beside the model, never larger than it
  const partNames: Record<SolidRegion, string> = { load_out: names.load_out, adhesive: "Adhesive", load_in: names.load_in };
  const ticks = scale ? solidTicks(scale) : [];
  return (
    <div className="joint-solid-stage">
    <div ref={holder} className="studio-canvas joint-solid" data-testid="joint-solid" data-drawn="false" data-display={display} data-look={look}
      data-bricks={counts.load_in + counts.load_out + counts.adhesive} data-edges={edges ? "true" : "false"} data-camera={camera.view}>
      <Canvas frameloop="demand" dpr={[1, 2]} gl={{ toneMapping: THREE.NoToneMapping, preserveDrawingBuffer: true }} onPointerMissed={() => pick(null)}
        camera={{ position: [long, -2 * long, long], up: [0, 0, 1], fov: 24, near: long / 2000, far: long * 40 }}>
        <ambientLight intensity={1.15} />
        <hemisphereLight args={["#ffffff", "#4a4f58", 0.9]} position={[0, 0, 1]} />
        <directionalLight position={[-2 * long, -4 * long, 6 * long]} intensity={1.3} />
        <directionalLight position={[4 * long, 3 * long, 2 * long]} intensity={0.4} />
        <group scale={[1, 1, k]}>
          {skins.map((skin, i) => <Skin key={skin.region} skin={skin} colours={colours[i]} edges={edges}
            {...(skin.region === "adhesive" ? { onAt: at, onPick: (x: number) => { const on = nearestColumn(report, x); if (on) pick({ part: { x: on.x } }); } } : {})} />)}
          {setup.bonding ? skins.filter((s) => s.bonded.length).map((skin) => <Bonded key={skin.region} skin={skin} />) : null}
        </group>
        {setup.load ? marks.pulled.map((p, i) => <Arrow key={i} from={[p[0], p[1], p[2] * k]} dir={[marks.way, 0, 0]} length={mark * 2.4} colour={LOAD} />) : null}
        {setup.supports ? (
          <>
            {marks.held.map((p, i) => <Hold key={`h${i}`} at={[p[0], p[1], p[2] * k]} back={[-marks.way, 0, 0]} size={mark} />)}
            {marks.through.map((p, i) => <Hold key={`t${i}`} at={[p[0], p[1], p[2] * k]} back={[0, 0, -1]} size={mark * 0.8} />)}
            <mesh position={[marks.across[0][0], marks.across[0][1], ((marks.across[0][2] + marks.across[1][2]) / 2) * k]} raycast={() => null}>
              <sphereGeometry args={[mark * 0.22, 14, 10]} /><meshBasicMaterial color={SUPPORT} />
            </mesh>
          </>
        ) : null}
        <OrbitControls makeDefault enableDamping={false} />
        <FitCamera at={`${long}|${thick}|${look}|${camera.n}`} view={camera.view} min={[box.min[0] - mark * (marks.way < 0 ? 2.6 : 1.2), box.min[1], box.min[2] * k - mark]} max={[box.max[0] + mark * (marks.way < 0 ? 1.2 : 2.6), box.max[1], box.max[2] * k]} free={free} />
        <ModelLabelsSync marks={drawn} layer={layer} free={free} />
        <HoverSync hover={hover} report={report} label={hoverLabel} place={placeOf} />
        <Drawn frame={holder} />
      </Canvas>
      <ModelLabels marks={drawn} layer={layer} />
      <HoverPin hover={hover} report={report} label={hoverLabel} />
      <div className="st-over">
        <StageTools testId="joint-solid-tools">
          <StageMenu label={SHORT[display]} name="Result" testId="joint-solid-display" groups={[{ items: displays.map((d) => ({ id: d.id, label: d.label, on: d.id === display, onPick: () => setDisplay(d.id) })) }]} />
          <StageMenu label="Layers" testId="joint-solid-layers" groups={[{ many: true, items: [
            { id: "edges", label: "Mesh", title: "The mesh's edges", on: edges, testId: "joint-solid-edges", onPick: () => setEdges(!edges) },
            ...lines.map((line) => ({ id: line.key, label: line.label, on: setup[line.key], testId: `joint-solid-${line.key}`, onPick: () => setSetup((s) => ({ ...s, [line.key]: !s[line.key] })) }))] }]} />
          <StageToggle on={look === "apart"} title="The parts lifted off the bondline" testId="joint-solid-look" onToggle={() => { setLook(look === "apart" ? "whole" : "apart"); setCamera((c) => ({ ...c, n: c.n + 1 })); }}>Pull apart</StageToggle>
          <ViewButton views={["home", "section", "top"] as const} testId="joint-solid-camera" onLook={(next) => setCamera((c) => ({ view: next, n: c.n + 1 }))} />
          {more ? <StageMenu label="More" testId="joint-menu-more" end groups={[more]} /> : null}
        </StageTools>
        <div className="st-key joint-solid-legend" data-testid="joint-solid-legend" data-top={ticks[0] ?? ""}>
          {scale ? (
            <>
              <div className="part-field-legend-t">{scale.title}{scale.unit ? `, ${scale.unit}` : ""}</div>
              <div className="part-field-legend-b">
                <div className="part-field-legend-sw" aria-hidden="true">{[...BANDS].reverse().map((c) => <i key={c} style={{ background: c }} />)}</div>
                <div className="part-field-legend-v">{ticks.map((t, i) => <span key={i} style={{ top: i * 12 - 6 }}>{t}</span>)}</div>
              </div>
              <div className="part-field-legend-n">{scale.note.split(". ")[0].replace(/\.?$/, ".")}</div>
            </>
          ) : <div className="part-field-legend-t">Materials</div>}
          {display === "materials" ? <ul className="joint-solid-parts">
            {(["load_out", "adhesive", "load_in"] as const).filter((region) => counts[region]).map((region) => (
              <li key={region}><i style={{ background: SOLID_PLAIN[region] }} aria-hidden="true" />{partNames[region]} · {counts[region].toLocaleString("en-US")} bricks</li>
            ))}
          </ul> : null}
          {look === "apart" ? <div className="part-field-legend-n" data-testid="joint-solid-apart-note">Parts lifted apart. Adhesive drawn {GLUE_DRAWN}× its thickness.</div> : null}
          {k > 1 ? <div className="part-field-legend-n">Thickness drawn {k}×.</div> : null}
        </div>
      </div>
    </div>
    {lines.some((line) => setup[line.key]) ? (
      <div className="joint-solid-setup" data-testid="joint-solid-setup">
        {lines.filter((line) => setup[line.key]).map((line) => (
          <p key={line.key}><i style={{ background: line.key === "supports" ? SUPPORT : line.key === "load" ? LOAD : BOND }} aria-hidden="true" /><span><b>{line.label}.</b> {line.words}</span></p>
        ))}
      </div>
    ) : null}
    <StageHint />
    </div>
  );
});
