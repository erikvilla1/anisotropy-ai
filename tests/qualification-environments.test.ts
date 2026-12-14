import assert from "node:assert/strict";
import { test } from "node:test";
import { curatedMaterials, materialDatasets } from "../lib/curated-materials";
import { environmentDatasets, qualificationEnvironments } from "../lib/qualification-environments";

// ADR-0229: a qualification report's cold, hot and hot-wet columns are datasets of their own beside its room-temperature record.
const bases = curatedMaterials.flatMap(m => materialDatasets(m)).filter(d => environmentDatasets(d).length);

test("every report's environments hang off the room-temperature record the library already holds", () => {
  assert.deepEqual(bases.map(d => d.datasetId).sort(), qualificationEnvironments.map(r => r.base).sort());
  for (const base of bases) assert.match(base.environment?.code ?? "", /^RT[DA]$/, base.datasetId);
});

test("each environment dataset keeps every value exactly as printed, with its page, and the room-temperature record's words", () => {
  for (const base of bases) {
    const report = qualificationEnvironments.find(r => r.base === base.datasetId)!;
    const made = environmentDatasets(base);
    assert.equal(made.length, report.environments.length);
    made.forEach((d, i) => {
      const env = report.environments[i];
      assert.deepEqual(d.environment, { code: env.code, temperatureF: env.temperatureF, moisture: env.moisture });
      assert.equal(d.id, base.id);
      assert.equal(d.source.url, base.source.url);
      assert.equal(d.source.page, report.summaryPage);
      assert.match(d.datasetId, new RegExp(`-${env.code.toLowerCase()}-measured-v1$`));
      assert.match(d.dataset, new RegExp(` · ${env.code} `));
      for (const [key, printed, page] of env.values) {
        const p = d.properties.find(q => q.key === key)!;
        assert.equal(p.value, Number(printed), `${d.datasetId} ${key}`);
        assert.equal(p.printedFigures ?? String(p.value), printed, `${d.datasetId} ${key}`);
        assert.equal(p.sourcePage, page);
        const like = base.properties.find(q => q.key === (key === "F12-max" ? "F12-offset" : key))!;
        assert.equal(p.unit, like.unit, `${d.datasetId} ${key}`);
        assert.equal(p.method, like.method, `${d.datasetId} ${key}`);
      }
      const keys = new Set(env.values.map(([key]) => key));
      assert.equal(d.elasticInputs !== undefined, ["E1t", "E2t", "G12", "nu12"].every(k => keys.has(k)), d.datasetId);
      assert.ok(!keys.has("SBS") || keys.size > 1, `${d.datasetId}: a set of short-beam strength alone is not a dataset`);
    });
  }
  const ids = curatedMaterials.flatMap(m => materialDatasets(m)).map(d => d.datasetId);
  assert.equal(new Set(ids).size, ids.length);
});

test("values read from the reports by hand stay where they were read", () => {
  const value = (datasetId: string, key: string) => curatedMaterials.flatMap(m => materialDatasets(m))
    .find(d => d.datasetId === datasetId)!.properties.find(p => p.key === key)!;
  // IM7 / 8552, CAM-RP-2009-015 Rev B: ETW is 250 °F wet; transverse compression p. 33, cold shear maximum p. 34
  assert.equal(value("ncamp-im7-8552-2019-etw-measured-v1", "F2c").value, 19.02);
  assert.equal(value("ncamp-im7-8552-2019-etw-measured-v1", "F2c").sourcePage, 33);
  assert.equal(value("ncamp-im7-8552-2019-ctd-measured-v1", "F12-max").value, 16.56);
  // T650 / 5320-1, CAM-RP-2013-002 Rev A, ETW2 250 °F wet shear at 5% strain
  assert.equal(value("ncamp-t650-5320-1-2017-etw2-measured-v1", "F12-5pct").value, 5.139);
  // T1100GC / TC380, CAM-RP-2025-021, ETW2 transverse tensile modulus
  assert.equal(value("ncamp-t1100gc-tc380-2025-etw2-measured-v1", "E2t").value, 0.7605);
  // IMS65 / EP2190, CAM-RP-2022-001, ETW3 250 °F wet compression, printed with its trailing zero
  assert.equal(value("ncamp-ims65-ep2190-2025-etw3-measured-v1", "F1c").printedFigures, "106.0");
});
