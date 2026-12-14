import { test } from "node:test";
import assert from "node:assert/strict";
import { adhesiveMaterials, adhesiveShearData } from "../lib/adhesive-materials";
import { curatedMaterials, materialDatasets } from "../lib/curated-materials";
import { provenanceOf } from "../lib/source-provenance";
import { sources } from "../services/material-monitor/sources";

// ADR-0230: the FAA's DOT/FAA/AR-02/97 Tables 2 and 3 as printed, one material per adhesive, its hot columns beside it.

test("every adhesive of the report is a library material with its two hot datasets after its room-temperature one", () => {
  assert.equal(adhesiveShearData.length, 18);
  for (const m of adhesiveMaterials) {
    assert.ok(curatedMaterials.includes(m));
    const sets = materialDatasets(m);
    assert.deepEqual(sets.map(d => d.environment!.code), ["RTD", "ETD", "ETW"]);
    assert.deepEqual(sets.map(d => [d.environment!.temperatureF, d.environment!.moisture]), [[76, "dry"], [180, "dry"], [180, "wet"]]);
    assert.equal(new Set(sets.map(d => d.datasetId)).size, 3);
    for (const d of sets) {
      assert.equal(d.elasticInputs, undefined); // an adhesive is never a ply's elastic input
      assert.ok(["Film adhesive", "Paste adhesive"].includes(d.architecture));
      for (const p of d.properties) assert.ok(p.sourcePage === 21 || p.sourcePage === 22, `${d.datasetId} ${p.key}`);
    }
  }
});

test("each value is the table's as printed, and a modulus the report could not give is left out, never zero", () => {
  const value = (id: string, code: string, key: string) => {
    const d = materialDatasets(adhesiveMaterials.find(m => m.id === id)!).find(x => x.environment!.code === code)!;
    return d.properties.find(p => p.key === key);
  };
  // Hand-read from the report: Table 2 (printed p. 14) and Table 3 (printed p. 15)
  assert.equal(value("fm-300", "RTD", "tau-apparent")!.value, 6.8042);
  assert.equal(value("fm-300", "RTD", "G-adhesive")!.value, 0.115);
  assert.equal(value("fm-300", "RTD", "G-adhesive")!.printedFigures, "0.1150");
  assert.equal(value("fm-300", "RTD", "bondline")!.value, 0.014);
  assert.equal(value("ea-9394", "ETW", "tau-apparent")!.value, 4.0856);
  assert.equal(value("ea-9394", "ETW", "G-adhesive")!.value, 0.0987);
  assert.equal(value("ea-9394", "ETW", "tau-apparent")!.sourcePage, 22);
  assert.equal(value("ea-9628", "ETD", "tau-apparent")!.value, 5.673);
  assert.equal(value("ea-9628", "ETD", "G-adhesive"), undefined);
  assert.equal(value("af-126", "ETW", "G-adhesive")!.value, 0.0069);
  for (const entry of adhesiveShearData) {
    for (const code of ["RTD", "ETD", "ETW"] as const) {
      const [strength, modulus] = entry[code];
      assert.equal(value(entry.id, code, "tau-apparent")!.value, Number(strength));
      assert.equal(value(entry.id, code, "G-adhesive")?.value, modulus === "**" ? undefined : Number(modulus));
    }
  }
});

test("the report is recorded with its fingerprint and rights evidence, and the revision monitor watches it for every adhesive", () => {
  const m = adhesiveMaterials[0];
  assert.equal(m.source.id, "faa-ar-02-97");
  assert.equal(m.source.rights, "open-publisher");
  assert.equal(provenanceOf(m.source.id).sha256, "a4248d3d8c201a03d887f8810774222b1fe4b8d8d71f45bbadc59120a4a4bc15");
  assert.match(provenanceOf(m.source.id).rightsEvidence, /available to the public/);
  const adapter = sources.find(s => s.id === "faa-ar-02-97")!;
  assert.deepEqual(adapter.materials.map(x => x.id).sort(), adhesiveMaterials.map(x => x.id).sort());
});
