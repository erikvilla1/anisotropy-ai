import { test } from "node:test";
import assert from "node:assert/strict";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { ProjectContext, type ProjectContextValue } from "../components/studio/project-context";
import { FeaRail } from "../components/workspace/fea-rail";
import { TensionScreen } from "../components/workspace/tension-screen";
import { routeMessage, type ChatState } from "../lib/chat-route";
import { emptyPlate } from "../lib/studio-plate";
import { newProject } from "../lib/project-store";
import { blankForm, exampleForm, PLATE_TEST, type StudioForm } from "../lib/studio-form";
import { STEP_CONTROL, stepControlShown } from "../lib/step-file";

// Where "Read from a CAD file (STEP)" is drawn (ADR-0147): in the Geometry step of both columns of the FEA page, for a plate, where the
// page reaches a service. The chat points to the control on the same answer, so it never names a control that is not on the page.
// The columns are drawn here as the server draws them, without a browser: the browser suites click the control.

const PLATE: StudioForm = { ...exampleForm("2026-12-01"), test: PLATE_TEST, length: "250", width: "150" };
const never = () => { throw new Error("nothing is asked of the service while a column is drawn"); };

/** What the page's columns read of the project (`useProject`), for a form as it stands before anything is checked or run. */
function shared(form: StudioForm, allTests: boolean): ProjectContextValue {
  const run = { checking: false, checked: null, job: null, fields: null, results: null, problem: "", live: null, clearChecked() {}, reset() {}, check: never, solve: never };
  const versions = { list: [], open: false, attribute() {}, show() {}, hide() {}, back() {}, current: null };
  const imported = { shown: false, model: null, show() {}, hide() {} };
  const value = { apiBaseUrl: "http://api.test", allTests, imports: allTests, plates: true, ansysModel: false, offersAll: true, project: newProject(form, "2026-12-01T10:00:00.000Z", "p-1"),
    form, plate: emptyPlate(), specimens: [], towAnswer: null, restored: false, setForm() {}, setPlate() {}, run, imported, past: { shown: false }, picked: null, place: null,
    proposed: null, emphasis: null, setEmphasis() {}, view: null, shownField: null, versions };
  return value as unknown as ProjectContextValue;
}

const drawn = (column: typeof FeaRail, form: StudioForm, apiBaseUrl: string, allTests: boolean): string =>
  renderToStaticMarkup(createElement(ProjectContext.Provider, { value: shared(form, allTests) }, createElement(column, { apiBaseUrl })));
const chat = (form: StudioForm, api: boolean): ChatState => ({ form, readOnly: false, results: false, facts: false, api, modelReads: true, onPlate: form.test === PLATE_TEST,
  ready: true, step: null, about: null, thread: null, sections: true, plates: true });
const CONTROL = 'data-testid="step-file-open"';

for (const [name, column, allTests] of [["the model tree", TensionScreen, false], ["the column of steps, where every test is offered", FeaRail, true]] as const) {
  test(`${name} draws the control in a plate's Geometry step, and the chat points to it only where it is drawn`, () => {
    for (const [form, api] of [[PLATE, "http://api.test"], [PLATE, ""], [exampleForm("2026-12-01"), "http://api.test"], [blankForm(), "http://api.test"]] as const) {
      const page = drawn(column, form, api, allTests);
      const there = page.includes(CONTROL);
      assert.equal(there, stepControlShown(form, Boolean(api)), `${form.test || "no test"} with${api ? "" : "out"} a service`);
      const route = routeMessage("can I import a step file?", chat(form, Boolean(api)));
      assert.equal(route.route === "about" && route.topic === "step-in", there, "the chat answers with the control exactly where the page has it");
      if (there) assert.ok(page.includes(STEP_CONTROL), "under the words the chat names it by");
    }
    const page = drawn(column, PLATE, "http://api.test", allTests);
    assert.equal(page.split(CONTROL).length - 1, 1, "once");
    assert.ok(page.indexOf(CONTROL) > page.indexOf("Geometry"), "in or after the Geometry step's heading");
    assert.ok(page.includes('role="status"') && page.includes('data-testid="step-announced"'), "with the line a screen reader is told a preview by");
  });
}
