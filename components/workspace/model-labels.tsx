"use client";

import { useEffect, useMemo, useRef, type RefObject } from "react";
import { useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";
import { edgeOf, placeLabels, type Box, type ModelMarksDrawn, type Place } from "@/lib/model-labels";
import type { FreeArea } from "./canvas-slots";

/** The labels over a model (ADR-0227 amendment 4), one layer for every model of the workspace: the load's arrows and what holds the model,
 * drawn at one size on the screen whatever the zoom, a dot at each labelled place and a line from it to its label, and the labels, each kept
 * clear of the others. `ModelLabels` is the page's part, over the canvas; `ModelLabelsSync` goes in the canvas and moves it at every frame. */
export function ModelLabels({ marks, layer }: { marks: ModelMarksDrawn; layer: RefObject<HTMLDivElement | null> }) {
  return (
    <div className="ml" ref={layer} aria-hidden="true">
      <svg>
        {marks.held.map((_, k) => <path key={k} className="ml-held" d="M0 0L-5 8.5H5Z" />)}
        {marks.arrows.map((_, k) => <path key={k} className="ml-arrow" />)}
        {marks.labels.map((l) => <line key={l.id} className="ml-lead" />)}
        {marks.labels.map((l) => <circle key={l.id} className="ml-dot" r={4} data-tone={l.tone} />)}
        {marks.picked ? <circle className="ml-dot ml-picked" r={5} /> : null}
      </svg>
      {marks.labels.map((l) => <div key={l.id} className="ml-label" data-tone={l.tone}><b data-testid={l.testId}>{l.head}</b>{l.note ? <span>{l.note}</span> : null}</div>)}
    </div>
  );
}

/** How long a load's arrow is drawn on the screen, in pixels, where the view is square on to it. */
const ARROW = 40;

/** `up` is how far a part has gone up where a model is pulled apart; with no part, how far the highest has. */
export function ModelLabelsSync({ marks, layer, free, up }: { marks: ModelMarksDrawn; layer: RefObject<HTMLDivElement | null>; free: FreeArea | null; up?: (part?: number) => number }) {
  const invalidate = useThree((s) => s.invalidate);
  const sizes = useRef<{ of: ModelMarksDrawn; w: number; boxes: { w: number; h: number }[]; over: Box[]; free: FreeArea | null } | null>(null);
  const v = useMemo(() => new THREE.Vector3(), []);
  useEffect(() => { sizes.current = null; invalidate(); }, [marks, free, invalidate]);
  useFrame(({ camera, size }) => {
    const el = layer.current;
    if (!el) return;
    const seen = (at: Place, more = 0): [number, number, boolean] => { v.set(at[0], at[1], at[2] + more).project(camera); return [((v.x + 1) / 2) * size.width, ((1 - v.y) / 2) * size.height, v.z <= 1]; };
    const each = <E extends Element>(cls: string, put: (e: E, k: number) => void) => el.querySelectorAll<E>(cls).forEach(put);
    const show = (e: SVGElement | HTMLElement, on: boolean) => { e.style.visibility = on ? "visible" : "hidden"; };
    each<SVGPathElement>(".ml-held", (e, k) => { const at = marks.held[k]; if (!at) return; const [x, y, on] = seen(at); e.setAttribute("transform", `translate(${x.toFixed(1)} ${(y + 3).toFixed(1)})`); show(e, on); });
    // an arrow as long on the screen as the load's direction is across the view, so one seen end on is a point and not a false direction
    const forward = camera.getWorldDirection(new THREE.Vector3());
    each<SVGPathElement>(".ml-arrow", (e, k) => {
      const arrow = marks.arrows[k];
      if (!arrow) return;
      const way = new THREE.Vector3(...arrow.way).normalize(), reach = camera.position.distanceTo(v.set(...arrow.at)) * 0.01;
      const [x, y, on] = seen(arrow.at), [x1, y1] = seen([arrow.at[0] + way.x * reach, arrow.at[1] + way.y * reach, arrow.at[2] + way.z * reach]);
      const across = Math.sqrt(Math.max(0, 1 - way.dot(forward) ** 2)), long = Math.hypot(x1 - x, y1 - y) || 1, ux = (x1 - x) / long, uy = (y1 - y) / long, L = ARROW * across;
      // a pull starts at the model and points away from it, a push ends at it
      const out = arrow.at[0] * arrow.way[0] + arrow.at[1] * arrow.way[1] >= 0, sx = out ? x : x - ux * L, sy = out ? y : y - uy * L, tx = sx + ux * L, ty = sy + uy * L;
      e.setAttribute("d", `M${sx.toFixed(1)} ${sy.toFixed(1)}L${(tx - ux * 7).toFixed(1)} ${(ty - uy * 7).toFixed(1)}M${tx.toFixed(1)} ${ty.toFixed(1)}l${(-ux * 11 - uy * 4.5).toFixed(1)} ${(-uy * 11 + ux * 4.5).toFixed(1)}l${(uy * 9).toFixed(1)} ${(-ux * 9).toFixed(1)}Z`);
      show(e, on && L > 6);
    });
    const names = [...el.querySelectorAll<HTMLElement>(".ml-label")];
    if (sizes.current?.of !== marks || sizes.current.w !== size.width || sizes.current.free !== free) {
      // the key and the buttons lie over the model too: a label stands clear of them
      const own = el.getBoundingClientRect(), over = [...(el.closest(".cv-shell")?.querySelectorAll(".st-key, .st-menu, .st-group, .mc-axes") ?? [])].map((e) => { const b = e.getBoundingClientRect(); return { x: b.left - own.left, y: b.top - own.top, w: b.width, h: b.height }; });
      sizes.current = { of: marks, w: size.width, boxes: names.map((e) => ({ w: e.offsetWidth, h: e.offsetHeight })), over, free };
    }
    const boxes = sizes.current.boxes, points = marks.labels.map((l): [number, number, boolean] => { const [x, y, on] = seen(l.at, l.part === undefined ? 0 : up?.(l.part)); return [x, y, on && x >= 0 && y >= 0 && x <= size.width && y <= size.height]; });
    const f = free && size.width - free.left - free.right > 80 && size.height - free.top - free.bottom > 80 ? free : { left: 0, right: 0, top: 0, bottom: 0 };
    const room = { x: f.left + 4, y: f.top + 4, w: size.width - f.left - f.right - 8, h: size.height - f.top - f.bottom - 8 };
    const keep: Box[] = (marks.keep ?? []).slice(1).map((b, k) => { // the strip between two of its lines, as a box on the screen
      const a = marks.keep![k], at = [seen(a.low), seen(a.high, up?.()), seen(b.low), seen(b.high, up?.())], xs = at.map((p) => p[0]), ys = at.map((p) => p[1]), x = Math.min(...xs), y = Math.min(...ys);
      return { x, y, w: Math.max(...xs) - x, h: Math.max(...ys) - y };
    });
    const placed = placeLabels(marks.labels.map((l, k) => ({ x: points[k][0], y: points[k][1], w: boxes[k]?.w ?? 0, h: boxes[k]?.h ?? 0, lead: !!l.lead })), room, sizes.current.over, keep);
    names.forEach((e, k) => { const b = placed[k]; if (!b) return; e.style.transform = `translate(${b.x.toFixed(1)}px, ${b.y.toFixed(1)}px)`; show(e, points[k][2]); });
    each<SVGLineElement>(".ml-lead", (e, k) => {
      const label = marks.labels[k], b = placed[k];
      if (!label || !b) return;
      const [x, y, on] = points[k], [ex, ey] = edgeOf(b, x, y);
      e.setAttribute("x1", x.toFixed(1)); e.setAttribute("y1", y.toFixed(1)); e.setAttribute("x2", ex.toFixed(1)); e.setAttribute("y2", ey.toFixed(1));
      show(e, on && !!label.lead && b.w > 0);
    });
    each<SVGCircleElement>(".ml-dot:not(.ml-picked)", (e, k) => { const p = points[k]; if (!p) return; e.setAttribute("cx", p[0].toFixed(1)); e.setAttribute("cy", p[1].toFixed(1)); show(e, p[2] && !!marks.labels[k]?.lead && (boxes[k]?.w ?? 0) > 0); }); // a label the page leaves out on a small screen takes its dot with it
    each<SVGCircleElement>(".ml-picked", (e) => { if (!marks.picked) return; const [x, y, on] = seen(marks.picked, marks.pickedPart === undefined ? 0 : up?.(marks.pickedPart)); e.setAttribute("cx", x.toFixed(1)); e.setAttribute("cy", y.toFixed(1)); show(e, on); });
  });
  return null;
}
