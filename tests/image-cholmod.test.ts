// The solver image builds scikit-sparse from source (ADR-0141 amendment 9): the version, the address and the checksum it builds
// from are the ones fea/uv.lock names, so the site and the tests hold the same package.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

test("the image builds the scikit-sparse the fea project locks", () => {
  const lock = readFileSync("fea/uv.lock", "utf8");
  const entry = lock.slice(lock.indexOf('name = "scikit-sparse"\nversion'));
  const [, version] = /version = "([^"]+)"/.exec(entry) ?? [];
  const [, url, sha] = /sdist = \{ url = "([^"]+)", hash = "sha256:([0-9a-f]{64})"/.exec(entry) ?? [];
  const dockerfile = readFileSync("Dockerfile", "utf8");
  assert.ok(version && url && sha, "the lock names the package's source");
  assert.ok(dockerfile.includes(`ARG SCIKIT_SPARSE=${url}\n`), "the same address");
  assert.ok(dockerfile.includes(`ARG SCIKIT_SPARSE_SHA256=${sha}\n`), "the same checksum");
  assert.ok(dockerfile.includes(`scikit_sparse-${version}.tar.gz`), "the same version");
});

test("the image asks for CHOLMOD for the runs of hundreds of solves alone, never for a part's one solve", () => {
  const dockerfile = readFileSync("Dockerfile", "utf8");
  assert.match(dockerfile, /^ENV ANISOTROPY_REPAIR_FACTOR=cholmod$/m);
  assert.doesNotMatch(dockerfile, /^ENV .*ANISOTROPY_FACTOR=/m);
});
