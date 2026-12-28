import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import test from "node:test";
import { lineOf, PLATES, setupOf } from "../scripts/batch/plate-times";

test("a plate is held along its edge at the least x and loaded along the one at the most, whatever order the map lists them in", () => {
  const edge = (id: string, x: number) => ({ id, centre_mm: [x, 0, 0] });
  const setup = setupOf({ walls: [{ id: "W1", edges: [edge("E1", 0), edge("E2", 75), edge("E3", 0), edge("E4", -75)] }] }, PLATES[0]) as
    { supports: { on: unknown }[]; loads: { on: unknown; force_N: number[] }[]; regions: { plies: unknown[] }[]; analysis: string };
  assert.deepEqual(setup.supports[0].on, [{ wall: "W1", edge: "E4" }]);
  assert.deepEqual(setup.loads[0].on, [{ wall: "W1", edge: "E2" }]);
  assert.deepEqual([setup.loads[0].force_N[0], setup.regions[0].plies.length, setup.analysis], [-20960, 16, "progressive"]);
  for (const plate of PLATES) assert.ok(existsSync(`scripts/batch/plates/${plate.file}`), plate.file);
});

test("the line says how long the plate waited and ran, and why its elements went back to the old mesh", () => {
  const progressive = { elements_along_fibres: false, not_along_fibres_because: "it ran out of time", ultimate_factor: 2.5, may_read_high_measured_percent: 70 };
  assert.equal(lineOf("plate", { job_id: "j", state: "done", result: { progressive } }, 4.4, 311.6),
    "plate: waited 4 s, ran 312 s; old mesh, since it ran out of time; breaks at 2.5 times its load; may read high by 70 %");
  assert.equal(lineOf("plate", { job_id: "j", state: "stopped", message: "Start it again." }, 0, 720), "plate: waited 0 s, ran 720 s; stopped: Start it again.");
});
