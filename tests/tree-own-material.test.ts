import { test } from "node:test";
import assert from "node:assert/strict";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { ProjectContext, type ProjectContextValue } from "../components/studio/project-context";
import { TensionScreen } from "../components/workspace/tension-screen";
import { emptyPlate } from "../lib/studio-plate";
import { newProject } from "../lib/project-store";
import { exampleForm, type StudioForm } from "../lib/studio-form";

// The model tree's Material step once an own material is set with no name, as the agents apply one: it reads as the engineer's own
// material, never as a material still to choose. Drawn as the server draws it, before anything is checked or run.

const never = () => { throw new Error("nothing is asked of the service while the tree is drawn"); };

function drawn(form: StudioForm): string {
  const run = { checking: false, checked: null, job: null, fields: null, results: null, problem: "", live: null, clearChecked() {}, reset() {}, check: never, solve: never };
  const versions = { list: [], open: false, attribute() {}, show() {}, hide() {}, back() {}, current: null };
  const value = { apiBaseUrl: "http://api.test", allTests: false, imports: false, plates: true, ansysModel: false, offersAll: true,
    project: newProject(form, "2026-12-01T10:00:00.000Z", "p-1"), form, plate: emptyPlate(), specimens: [], towAnswer: null, restored: false, setForm() {},
    setPlate() {}, run, imported: { shown: false, model: null, show() {}, hide() {} }, past: { shown: false }, picked: null, place: null, proposed: null,
    emphasis: null, setEmphasis() {}, view: null, shownField: null, versions } as unknown as ProjectContextValue;
  return renderToStaticMarkup(createElement(ProjectContext.Provider, { value }, createElement(TensionScreen, { apiBaseUrl: "http://api.test" })));
}

/** The note on the Material step's heading. */
const materialNote = (tree: string): string | undefined => tree.match(/ws-panel-title">Material<\/span><span class="ws-panel-note">([^<]*)</)?.[1];

const OWN: StudioForm = { ...exampleForm("2026-12-01"), test: "three-point bending", span: "48", library: "", own_E1: "120000", own_E2: "8000",
  own_G12: "4000", own_nu12: "0.3", ply_thickness: "0.2" };

test("an own material set with no name reads as the engineer's own in the tree, its rows open, not as one to choose", () => {
  const tree = drawn(OWN);
  assert.equal(materialNote(tree), "My own material");
  assert.ok(tree.includes('<option value="own" selected="">') && tree.includes('data-testid="own-material"'), "its rows are open to change");
  assert.equal(materialNote(drawn({ ...OWN, own_name: "Ply X" })), "Ply X");
  // with no material at all the step still asks for one
  assert.equal(materialNote(drawn({ ...OWN, own_E1: "", own_E2: "", own_G12: "", own_nu12: "" })), "choose one");
});
