"use client";

import { useState } from "react";
import { shown } from "@/lib/repair";
import { CATEGORICAL } from "@/lib/studio-colors";
import { pullGraph, pullNear, type ProgressiveWords, type PullStack, type ShownIn } from "@/lib/part-progressive";
import { CardPlot } from "./card-plot";
import { axisTicks } from "./repair-drawings";

/** How tall the graph in the band under the part is drawn, as the other pages' are. */
const BAND = 164;
const LINE = CATEGORICAL[0], PEAK = CATEGORICAL[1], STAGE = "#e8e8e8";

/** A pull's curve in the band under the part (ADR-0172 amendment 22): the moved support's force against its move, solid up to the
 * largest force and dashed past it, each stage numbered as the details' table numbers it. It joins the solve's own points; pointing at
 * it reads the nearest of them, never a value between two. */
export function PullPlot({ words, units }: { words: ProgressiveWords; units: ShownIn }) {
  const [at, setAt] = useState<number | null>(null);
  const graph = pullGraph(words, units);
  if (!graph) return null;
  const ticks = axisTicks(0, graph.reach);
  if (ticks[ticks.length - 1] < graph.reach) ticks.push(graph.reach);
  const near = at === null ? null : pullNear(words, units, at);
  const fell = graph.falling.length > 1;
  return (
    <figure className="band-plot" data-testid="pull-plot" data-settled={words.settled}>
      <figcaption><span>Force on {words.support} against its move <small>{graph.force} against {graph.move}{words.stages.length ? ", stages numbered as in Details" : ""}</small></span></figcaption>
      <CardPlot testId="pull-curve" tall={BAND} unit={graph.force} across={`${graph.move} moved`} alt={graph.alt}
        bounds={ticks.map((x) => ({ x, label: shown(x, 3) }))} cursor={near} onCursor={setAt}
        marks={graph.marks.map((m) => ({ x: m.x, y: m.y, text: m.text, color: m.peak ? PEAK : STAGE, under: m.under }))}
        series={[{ name: "Up to the largest force", color: LINE, points: graph.rising },
          ...(fell ? [{ name: "Past the largest force", color: LINE, dash: "5 4", points: graph.falling }] : [])]} />
    </figure>
  );
}

/** What a ply's colour in the picture says, beside the words of each ply. */
const STATES: Record<PullStack["plies"][number]["state"], string> = { fibre: "Fibres failed", matrix: "Matrix failed", sound: "Did not fail" };

/** A pull in the details (ADR-0172 amendment 22): the curve's stages in a table, numbered as on the curve; each region's laminate
 * drawn ply by ply with the modes each failed in; the largest force on each mesh; and the solve's own account with the fracture
 * energies it used. Under loads raised there is no curve: the laminate and the account are shown. */
export function PullDetails({ words, stacks, what = "part" }: { words: ProgressiveWords; stacks: PullStack[];
  /** what was followed: a part, or the model of an imported file (ADR-0105 amendment 2) */ what?: "part" | "model" }) {
  return (
    <>
      {words.stages.length ? (
        <section className="studio-panel" data-testid="part-pull-stages">
          <h3>The stages of the pull</h3>
          <div className="studio-table-scroll">
            <table className="studio-table studio-table-compact">
              <thead><tr><th scope="col" className="studio-num-head">On the curve</th><th scope="col">What happens</th><th scope="col" className="studio-num-head">Move of {words.support}</th>
                <th scope="col" className="studio-num-head">Force</th><th scope="col">When</th></tr></thead>
              <tbody>{words.stages.map((s) => (
                <tr key={s.n} data-peak={s.peak ? "true" : undefined}><td className="studio-num">{s.n}</td><th scope="row" className="studio-text-cell">{s.what}</th>
                  <td className="studio-num">{s.move}</td><td className="studio-num">{s.force}</td><td>{s.peak ? "" : s.when}</td></tr>
              ))}</tbody>
            </table>
          </div>
          {words.stiffness ? <p className="studio-muted" data-testid="part-pull-stiffness">The {what} starts at a stiffness of {words.stiffness}.{words.first ? ` Its first ply failure, at the worst point of a ply, is at ${words.first}.` : ""}</p> : null}
        </section>
      ) : null}
      {stacks.length ? (
        <section className="studio-panel" data-testid="part-pull-plies">
          <h3>Each ply&apos;s failures</h3>
          {stacks.map((stack) => (
            <div key={stack.region} className="pull-stack" data-region={stack.region}>
              {stacks.length > 1 ? <p className="pull-stack-name">{stack.region} · {stack.walls.join(", ")}</p> : null}
              <ol aria-label={`The laminate of ${stack.region}, ply 1 first`}>
                {stack.plies.map((ply) => (
                  <li key={ply.ply} data-state={ply.state} data-ply={ply.ply} title={ply.said}>
                    <span className="pull-ply-n">{ply.ply}</span>
                    <span className="pull-ply-bar" aria-hidden="true" style={{ ["--ply-turn" as string]: `${-ply.degrees}deg` }} />
                    <span className="pull-ply-angle">{ply.angle}°</span>
                    <span className="pull-ply-modes">{ply.modes.length
                      ? ply.modes.map((m) => `${m.mode} from ${m.force === "–" ? m.move : `${m.move}, ${m.force}`}${m.when ? `, ${m.when}` : ""}`).join("; ")
                      : "Did not fail"}</span>
                  </li>
                ))}
              </ol>
              <p className="studio-muted" data-testid="part-pull-plies-says">{stack.says}</p>
            </div>
          ))}
          <p className="pull-key" aria-hidden="true">{(["fibre", "matrix", "sound"] as const).map((state) => <span key={state} data-state={state}><i />{STATES[state]}</span>)}
            <span>Ply 1 first, as the layup lists them; the lines run along each ply&apos;s fibres</span></p>
        </section>
      ) : null}
      {words.meshes.length ? (
        <section className="studio-panel" data-testid="part-pull-meshes">
          <h3>The largest force as the mesh is refined</h3>
          <div className="studio-table-scroll">
            <table className="studio-table studio-table-compact">
              <thead><tr><th scope="col" className="studio-num-head">Element size</th><th scope="col" className="studio-num-head">Elements</th>
                <th scope="col" className="studio-num-head">Largest force</th><th scope="col" className="studio-num-head">At a move of</th></tr></thead>
              <tbody>{words.meshes.map((m) => <tr key={m.size}><td className="studio-num">{m.size}</td><td className="studio-num">{m.elements}</td><td className="studio-num">{m.largest}</td><td className="studio-num">{m.at}</td></tr>)}</tbody>
            </table>
          </div>
          <p className="studio-muted" data-testid="part-pull-settled">{words.unsettled ?? "The largest force has settled on these meshes."}</p>
        </section>
      ) : null}
      <section className="studio-panel" data-testid="part-pull-account">
        <h3>How the {what} was followed to failure</h3>
        <p className="studio-muted">{words.says}</p>
        {words.energies.length ? <p className="studio-muted" data-testid="part-pull-energies">Fracture energies used. {words.energies.join("; ")}.</p> : null}
        <p className="studio-muted">{words.note}</p>
      </section>
    </>
  );
}
