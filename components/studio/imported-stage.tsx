"use client";

import { progressiveWords, pullStacks } from "@/lib/part-progressive";
import { importProblemWords, importText } from "@/lib/studio-copy";
import type { ImportedPull } from "@/lib/studio-api";
import { PullDetails, PullPlot } from "@/components/workspace/part-pull";
import { PreviewScene } from "./coupon-studio";
import { useProject } from "./project-context";
import { ResultsView } from "./results-view";

/** An imported model followed to failure (ADR-0105 amendment 2), as the results view places it: leading the answer, the largest force
 * on the boundary that moves, the first ply failure and whether the largest has settled; in the band, the force against the move with
 * its stages numbered; opening the details, the stages, each ply's failures and the solve's own account, as a part's pull is shown.
 * Every number is the solve's own. The fields beside it are the model's first solve, and the answer says so. */
function followedOf(pull: ImportedPull) {
  const words = progressiveWords(pull, pull.shown_in);
  if (!words || !words.pulled) return null;
  const first = importText(pull.first_solve);
  return {
    answer: (
      <>
        <h2 data-testid="import-pull-heading" data-settled={words.settled}>Largest force {words.value}</h2>
        <dl className="band-rows" data-testid="import-pull">
          <div><dt>On {words.support}</dt><dd>{words.beside}</dd></div>
          <div><dt>First ply failure</dt><dd>{words.first ?? "none within the move stated"}</dd></div>
          {words.stiffness ? <div><dt>Starts at</dt><dd>{words.stiffness}</dd></div> : null}
        </dl>
        <p className="band-note" data-testid="import-pull-note">Followed to failure as its boundary moves{words.settled ? "." : ", on the file’s own mesh alone: not settled."}{words.high ? ` ${words.high}` : ""}
          {first ? " The colours are the first solve’s, at the whole move stated with no ply failed." : ""}</p>
      </>
    ),
    chart: <PullPlot words={words} units={pull.shown_in} />,
    details: (
      <>
        <PullDetails words={words} stacks={pullStacks(pull, pull, pull.shown_in)} what="model" />
        {first ? <p className="studio-muted" data-testid="import-pull-first-solve">{first}</p> : null}
      </>
    ),
  };
}

/** The centre of the workspace while a model brought in as a file has it (ADR-0105): the results when it was solved, the model as read
 * when it was not, and why when the file was refused. Every number is the fea package's, on the file as it stands. */
export function ImportedStage({ apiBaseUrl }: { apiBaseUrl: string }) {
  const { imported, setPicked, place, emphasis, view, setShownField } = useProject();
  const { model, busy } = imported;
  if (!model || model.state === "refused") {
    return (
      <section className="studio-output">
        <div className="studio-empty" data-testid="import-empty" data-state={busy ? "busy" : model ? "refused" : "none"}>
          <h3>{busy ? "Reading the model" : model ? "The file was not read" : "No model yet"}</h3>
          <p>{busy ? "The file is read and solved as it stands." : model ? importProblemWords(model) : "Choose an Abaqus input file (.inp) and the units it is written in."}</p>
        </div>
      </section>
    );
  }
  const seconds = model.seconds < 10 ? model.seconds.toFixed(1) : String(Math.round(model.seconds));
  return (
    <section className="studio-output" data-testid="import-stage" data-state={model.state}>
      {model.state === "solved" && model.fields ? (
        <>
          <p className="studio-live-banner" data-testid="import-banner">
            <strong>Imported model</strong> ({seconds} s). Solved as the file states it: no mesh study, and not checked against a second solver.
            {model.pull ? " Then followed to failure as its boundary moves." : ""}
          </p>
          <ResultsView fields={model.fields} explanation={model.explanation} job={null} apiBase={apiBaseUrl} preview={model.preview} showFiles={false}
            onPicked={setPicked} place={place} emphasis={emphasis} view={view} onShown={setShownField} followed={model.pull ? followedOf(model.pull) : null} />
        </>
      ) : (
        <>
          <p className="studio-alert" role="alert" data-testid="import-unsolved">{importProblemWords(model)}</p>
          {model.preview ? <PreviewScene preview={model.preview} emphasis={emphasis} /> : null}
        </>
      )}
    </section>
  );
}
