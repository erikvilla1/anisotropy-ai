"use client";

import { useEffect, useState, type CSSProperties } from "react";
import { X } from "lucide-react";
import { holeSizes, idList, pickKey, pickWords, type HoleSize, type PartPick } from "@/lib/part-pick";
import { shown } from "@/lib/wing";
import { usePart } from "./part-context";

const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);

/**
 * A hole, an edge or a corner picked on the model, in a readout as a wall's is (ADR-0172 amendment 13): what it is and its sizes, as
 * the reader found them. A hole clicked on a part drawn from its named sizes offers each size that draws it, with the design's words,
 * and draws the part again at the value given, as a size taken from a study is (`takeSize`); what the engineer lets change holds there
 * as everywhere. Pointed at, it only names itself.
 */
export function PickReadout({ pick, clicked, style, onClose }: { pick: PartPick; clicked: boolean; style: CSSProperties; onClose: () => void }) {
  const { map, drawing, modelDesign, libraryDesign, features, featuresRead, designSizes, readFeatures, reading } = usePart();
  const said = map ? pickWords(map, drawing, pick) : null;
  const asksSizes = clicked && !!pick.hole && modelDesign !== null;
  useEffect(() => { if (asksSizes && !featuresRead) readFeatures(); }, [asksSizes, featuresRead, readFeatures]);
  if (!said) return null;
  const sizes = asksSizes && modelDesign ? holeSizes(pick, modelDesign.description, features, designSizes) : null;
  return (
    <div className="studio-panel studio-readout cv-readout part-wall-readout part-pick-readout" data-testid="part-picked" data-pick={pickKey(pick)} style={style}>
      <h3><span data-testid="part-picked-title">{said.title}</span>
        {clicked ? (
          <button type="button" className="icon-button cv-readout-close" onClick={onClose} title="Close" data-testid="part-picked-close">
            <X size={14} aria-hidden={true} /><span className="sr-only">Close the readout</span></button>
        ) : null}</h3>
      {said.lines.map((line) => <p key={line}>{line}</p>)}
      {clicked && pick.hole ? (
        modelDesign === null ? (
          <p className="part-pick-note" data-testid="part-picked-sizes" data-state="none">
            {libraryDesign?.proposed ? "No named size draws it yet: take the named sizes the CAD agent found for this part to change it."
              : "No named size draws it: the part is your file as it was read."}</p>
        ) : sizes === null ? (
          <p className="part-pick-note" data-testid="part-picked-sizes" data-state={featuresRead ? "none" : "reading"}>
            {featuresRead ? "No named size of the model's design draws this hole." : "Reading which named sizes draw it…"}</p>
        ) : sizes.length === 0 ? (
          <p className="part-pick-note" data-testid="part-picked-sizes" data-state="none">Its design draws it at numbers of its own: no named size draws it.</p>
        ) : (
          <div className="part-pick-sizes" data-testid="part-picked-sizes" data-state="sizes">
            {sizes.map((size) => <SizeField key={`${size.name}:${size.value}`} size={size} busy={reading} />)}
          </div>
        )
      ) : null}
    </div>
  );
}

/** One named size of a picked hole: the design's words for it, its value to change, and what else it sizes. */
function SizeField({ size, busy }: { size: HoleSize; busy: boolean }) {
  const { takeSize } = usePart();
  const [text, setText] = useState(String(size.value));
  const [said, setSaid] = useState<string | null>(null);
  const [drawing, setDrawing] = useState(false);
  const value = Number(text);
  const changed = text.trim() !== "" && Number.isFinite(value) && value !== size.value;
  const count = size.unit === "count";
  async function draw() {
    if (!changed) return;
    setDrawing(true);
    setSaid(null);
    try {
      setSaid(await takeSize(size.name, value));
    } finally {
      setDrawing(false);
    }
  }
  const also = size.also.length ? `Also sizes ${idList(size.also)}${size.more ? " and other parts of the shape" : ""}.` : size.more ? "Also sizes other parts of the shape." : null;
  return (
    <form className="part-pick-size" data-testid="part-picked-size" data-size={size.name} onSubmit={(e) => { e.preventDefault(); void draw(); }}>
      <label htmlFor={`pick-${size.name}`}>{capital(size.role)}</label>
      <div className="part-pick-size-row">
        <input id={`pick-${size.name}`} type="number" inputMode="decimal" step={count ? 1 : "any"} min={count ? 1 : undefined} value={text}
          onChange={(e) => setText(e.target.value)} disabled={drawing || busy} data-testid="part-picked-size-value" aria-describedby={also ? `pick-${size.name}-also` : undefined} />
        <span className="part-pick-unit">{count ? "" : size.unit}</span>
        <button type="submit" className="studio-text-button" disabled={!changed || drawing || busy} data-testid="part-picked-size-draw">
          {drawing ? "Drawing…" : "Draw"}</button>
      </div>
      {also ? <p id={`pick-${size.name}-also`} className="part-pick-note">{also}</p> : null}
      {said ? <p className="part-pick-note studio-alert" role="status" data-testid="part-picked-size-said">{said}</p> : null}
      <span className="sr-only">Now {shown(size.value, 6)} {size.unit}</span>
    </form>
  );
}
