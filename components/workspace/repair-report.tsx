"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { analyzeRepair, StudioError } from "@/lib/studio-api";
import { answerWords, bondWords, EMPTY_REPAIR, needsWords, pliesWords, repairEmpty, repairFileName, sameRepair, sentence, statedGroups, type RepairAnswer, type RepairDescription } from "@/lib/repair";
import { REPAIR_HREF } from "@/lib/workspaces";
import { lastOf, openConversation } from "@/lib/conversation";
import { makeId } from "@/lib/project-store";
import { conversationStore } from "@/lib/studio-api";
import { browserStorage } from "@/components/studio/project-context";
import { withFactorSaid, type FactorSaid } from "@/lib/repair-safety";
import { keptRepairValues, legacyRepair, type KeptBond, type KeptPlies, type KeptSolve } from "./repair-context";
import { BondResults, LapTable, Limits, PliesResults, SizesTable, SliceResults } from "./repair-details";
import { BondChart, ForceChart, HeldCurve, LetGoChart, LoadCurve, sliceCaption, SliceDrawing, SliceLegend } from "./repair-drawings";

/** The repair's report (ADR-0135): a conversation's repair, laid out for paper. It reads the repair and the last solved slice kept with
 * it (ADR-0235), asks for the hand calculation again, and prints what the page shows: what the repair is, its slice, the
 * hand calculation, the solved slice, the bond followed until it lets go (ADR-0140) and the repair carried until its plies and its
 * bond cannot hold the load (ADR-0141) when they belong to this repair, and what the analysis is not. The browser's own print saves it as a PDF. Every number is the engine's or the solver's. */
export function RepairReport({ apiBaseUrl }: { apiBaseUrl: string }) {
  const [repair, setRepair] = useState<RepairDescription | null>(null);
  const [kept, setKept] = useState<KeptSolve | null>(null);
  const [keptBond, setKeptBond] = useState<KeptBond | null>(null);
  const [keptPlies, setKeptPlies] = useState<KeptPlies | null>(null);
  const [stated, setStated] = useState<FactorSaid>(undefined); // the factors of safety stated in the conversation (ADR-0136 amendment 14)
  const [answer, setAnswer] = useState<RepairAnswer | null>(null);
  const [problem, setProblem] = useState("");
  const [printed, setPrinted] = useState("");

  const [back, setBack] = useState(REPAIR_HREF);
  useEffect(() => { // the conversation the address names, else the last one open here (ADR-0235): read, never written
    const controller = new AbortController();
    const storage = browserStorage();
    const address = new URL(window.location.href).searchParams.get("c");
    const fresh = address === "new";
    const asked = fresh ? null : address ?? lastOf(storage, "repair");
    const at = { store: conversationStore(apiBaseUrl), storage, writer: "report", makeId };
    void openConversation("repair", { asked, fresh }, at).then(({ copy, where }) => {
      if (controller.signal.aborted) return;
      const values = keptRepairValues(copy.values) ?? (asked || fresh ? null : keptRepairValues(legacyRepair()?.values));
      const found = values?.repair ?? EMPTY_REPAIR;
      setRepair(found);
      setKept(values?.solve ?? null);
      setKeptBond(values?.bond ?? null);
      setKeptPlies(values?.plies ?? null);
      setStated(values?.stated);
      if (where !== "new") setBack(`${REPAIR_HREF}?c=${copy.id}`);
      setPrinted(new Date().toLocaleDateString("en-US", { year: "numeric", month: "long", day: "numeric" }));
      if (repairEmpty(found)) { setProblem("No repair is stated in this conversation yet, so there is nothing to report. State one, or start from the example, on its page."); return; }
      if (!apiBaseUrl) { setProblem("The analysis service is not set up on this page."); return; }
      analyzeRepair(apiBaseUrl, { repair: found }, controller.signal).then(setAnswer).catch((error) => {
        if (controller.signal.aborted) return;
        setProblem(error instanceof StudioError ? error.message : "The repair could not be worked. Try again.");
      });
    });
    return () => controller.abort("left");
  }, [apiBaseUrl]);

  const title = repair && typeof repair.title === "string" && repair.title.trim() ? repair.title.trim() : "Untitled repair";
  useEffect(() => { // the browser offers the page's title as the PDF's file name: the repair's own name while it prints
    if (!repair) return;
    let before = "";
    const naming = () => { before = document.title; document.title = repairFileName(repair, "pdf").replace(/\.pdf$/, "-report"); };
    const restoring = () => { if (before) document.title = before; before = ""; };
    window.addEventListener("beforeprint", naming);
    window.addEventListener("afterprint", restoring);
    return () => { window.removeEventListener("beforeprint", naming); window.removeEventListener("afterprint", restoring); };
  }, [repair]);

  // the solve belongs to this report only when it was made of the repair this browser holds now, value for value
  const solve = answer && kept && sameRepair(kept.repair, repair) ? kept.solve : null;
  const staleSolve = answer !== null && kept !== null && !solve;
  // and so does the followed bond
  const bond = answer && keptBond && sameRepair(keptBond.repair, repair) ? keptBond.bond.report : null;
  const bondSaid = bond ? bondWords(bond) : null;
  // and the run with the plies damaging, once it is done, with its second run on a finer mesh when that is done too, and its third
  const carried = answer && keptPlies && sameRepair(keptPlies.repair, repair) && keptPlies.run.state === "done" ? keptPlies.run.report : null;
  const carriedFiner = carried && keptPlies?.finer?.state === "done" ? keptPlies.finer.report : null;
  const carriedSettle = carriedFiner && keptPlies?.settle?.state === "done" ? keptPlies.settle.report : null; // the third, on three meshes (ADR-0141 amendment 7)
  const how = ["hand calculation", solve ? "the solved slice" : "", bond ? "following the bond" : "", carried ? "carrying the repair with its plies damaging" : ""].filter(Boolean);
  const words = answer ? answerWords(answer.report) : null;
  let section = 0;
  const next = () => { section += 1; return section; };

  return (
    <div className="repair-report-page" data-testid="repair-report-page">
      <div className="repair-report-bar">
        <Link className="studio-button" href={back} data-testid="repair-report-back">Back to the repair</Link>
        <button type="button" className="studio-button studio-button-primary" onClick={() => window.print()} disabled={!answer} data-testid="repair-report-print">Print or save as PDF</button>
        <span className="studio-hint">In the print window, choose “Save as PDF” as the printer.</span>
      </div>
      <article className="repair-report" data-testid="repair-report" data-state={answer ? "ready" : problem ? "problem" : "working"}>
        <header className="repair-report-head">
          <p className="repair-report-eyebrow">Patch repair report</p>
          <h1 data-testid="repair-report-title">{title}</h1>
          <p className="repair-report-meta">{printed ? `Printed ${printed}` : ""}{answer ? ` · Anisotropy ${answer.engine_version}` : ""}</p>
        </header>
        {problem ? <p className="studio-alert" role="alert" data-testid="repair-report-problem">{problem}</p> : null}
        {!answer && !problem ? <p role="status">Working the repair…</p> : null}
        {answer && words && repair ? (
          <>
            <section className="repair-report-summary" data-testid="repair-report-summary">
              <h2>Summary</h2>
              <p><strong>{words.headline}.</strong> {withFactorSaid(words.detail, stated)}</p>
              {solve ? <p data-testid="repair-report-solve-line">Solved slice: {sentence(solve.headline)}</p>
                : <p data-testid="repair-report-solve-line">{staleSolve ? "The slice was solved for an earlier state of this repair, so its results are left out of this report."
                  : answer.needs.length ? `The slice was not solved. ${needsWords(answer.needs)}` : "The slice was not solved for this report; the bondline is worked by hand only."}</p>}
              {bondSaid ? <p data-testid="repair-report-bond-line">Bond followed: {withFactorSaid(bondSaid.card, stated)}</p> : null}
              {carried ? <p data-testid="repair-report-plies-line">Carried with the plies damaging: {withFactorSaid(pliesWords(carried).card, stated)}</p> : null}
              <p className="repair-report-facts">{words.facts.join(" · ")}</p>
            </section>

            <section>
              <h2>{next()}. The repair as stated</h2>
              {typeof repair.source === "string" && repair.source.trim() ? <p className="repair-report-note">{repair.source}</p> : null}
              <div className="repair-report-stated" data-testid="repair-report-stated">
                {statedGroups(repair).map((group) => (
                  <table className="studio-table" key={group.title}>
                    <thead><tr><th colSpan={2}>{group.title}</th></tr></thead>
                    <tbody>{group.rows.map(([name, value]) => <tr key={name}><th scope="row">{name}</th><td>{value}</td></tr>)}</tbody>
                  </table>
                ))}
              </div>
            </section>

            <section>
              <h2>{next()}. The repair as measured</h2>
              <figure className="repair-report-figure">
                <SliceDrawing report={answer.report} views={answer.views} />
                <SliceLegend report={answer.report} />
                <figcaption>{sliceCaption(answer.report, answer.views)}</figcaption>
              </figure>
              <SizesTable report={answer.report} />
            </section>

            <section>
              <h2>{next()}. The bondline by hand</h2>
              <p>The lap is worked one step at a time. Over each step the patch and the laminate under it are two bars that stretch along the load, joined by an adhesive that carries shear only. The force passes from one bar to the other through the adhesive, most of it near the ends of each step. The steps are joined by the force the patch carries where one ends and the next begins.</p>
              {answer.views.lap ? (
                <figure className="repair-report-figure">
                  <BondChart report={answer.report} views={answer.views} slice={solve?.report ?? null} />
                  <figcaption>The adhesive&apos;s stresses along the bond, on the scale of the slice above. The upright lines are the ends of the lap&apos;s steps.</figcaption>
                </figure>
              ) : <p>No load is stated, so the lap is described and not worked.</p>}
              <LapTable report={answer.report} />
            </section>

            {solve ? (
              <section data-testid="repair-report-slice">
                <h2>{next()}. The solved slice</h2>
                <p>The half slice drawn above is meshed, every ply and the adhesive as it is, and solved as a plane held flat across the load, or, for a strip gripped at its ends, free to bend between the grips. It adds what the hand calculation leaves out: the stress that peels the patch off, and each ply&apos;s own stresses.</p>
                <SliceResults slice={solve.report} stale={false} factor={stated} />
                <figure className="repair-report-figure">
                  <ForceChart report={answer.report} views={answer.views} slice={solve.report} />
                  <figcaption>The force per unit width in the patch and in the laminate along the slice.</figcaption>
                </figure>
              </section>
            ) : null}

            {bond ? (
              <section data-testid="repair-report-bond">
                <h2>{next()}. The bond followed until it lets go</h2>
                <p>The same slice is loaded again with the adhesive on the flat bondline as a line that carries stress up to its strength, then softens, and has parted once its fracture energy is spent. The load is raised step by step, each state settled before the next, until it can grow no further.</p>
                <BondResults bond={bond} stale={false} slice={solve?.report ?? null} factor={stated} />
                <figure className="repair-report-figure">
                  <LoadCurve bond={bond} />
                  <figcaption>The load per unit width against the length of bond past its strength, softening or parted. Every point is a settled state.</figcaption>
                </figure>
                {bond.let_go ? (
                  <figure className="repair-report-figure">
                    <LetGoChart report={answer.report} views={answer.views} bond={bond} />
                    <figcaption>The adhesive&apos;s shear stress along the bond as it first softens and at the load at which it lets go, on the scale of the slice above.</figcaption>
                  </figure>
                ) : null}
              </section>
            ) : null}

            {carried ? (
              <section data-testid="repair-report-plies">
                <h2>{next()}. The repair carried until it cannot hold the load</h2>
                <p>The same slice is loaded once more with the plies able to fail as well as the bond. A ply can break across its fibres and crack along them; each begins at the ply&apos;s strength and then softens until the ply&apos;s fracture energy for that crack is spent. The slice is held under a load until its damage stops growing, the load is raised, and the largest load it holds is closed in on from both sides.</p>
                <PliesResults plies={carried} finer={carriedFiner} third={carriedSettle} stale={false} factor={stated} />
                <figure className="repair-report-figure">
                  <HeldCurve plies={carried} />
                  <figcaption>Every load per unit width the slice held{carried.range ? " with its values as stated" : ""}, against {carried.model.gauge ? "the strain its gauge read, as a test draws it" : <>how far the panel&apos;s end had moved</>}. The dashed line is the smallest load found that it does not hold.</figcaption>
                </figure>
              </section>
            ) : null}

            <section className="repair-report-last">
              <h2>{next()}. What these numbers are not</h2>
              <Limits />
              <p className="repair-report-foot">Every number in this report was computed from the repair as stated in section 1, by {how.length > 1 ? `${how.slice(0, -1).join(", by ")} or by ${how[how.length - 1]}` : how[0]}. None was typed or estimated.</p>
            </section>
          </>
        ) : null}
      </article>
    </div>
  );
}
