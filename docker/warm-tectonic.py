"""Fill Tectonic's cache at image build (ADR-0056), so a running container never downloads a TeX file.

Tectonic fetches each package, font and format file from its bundle the first time a document needs it. Inside the solver
container the network may be off, so this script builds the real thing once, at image build time: the public IM7/8552 coupon
(tests/fixtures/studio/values.json, the studio's values fixture; never a team coupon, ADR-0042) goes through
fea/tools/run_coupon.py to its package with the PDF, exactly as a job runs it, and every TeX file the coupon document asks
for lands in the cache. A hand-written warm-up document lagged the real one (the first try missed `\\boldsymbol`'s font), so
the real document is the warm-up. The coupon's files are removed afterwards: the image carries no run. The CI job `image` then
proves the cache is complete by running the same job with the network off (docker/check-image.py).

A project's report as the Report agent typesets it (api report_document.py, ADR-0192 amendment 5) is built here too, from the
public example wing's report the page is tested with (tests/fixtures/report/wing-report.json); the CI job `image` builds it again with the
network off.

The document of a model sent from Abaqus (docs/models/upload.py, ADR-0094 step 7) is built here too, from the public comparison the
page's card is tested with (tests/fixtures/abaqus/differs.json): it shares the coupon document's preamble, and building it once
puts any file it alone asks for in the cache. The CI job `image` builds it again with the network off.

Run from the repository root with the fea environment: `uv run --project fea python docker/warm-tectonic.py`. It refuses to run
where `.local/` already exists (a laptop with its private workspace), because it deletes that folder when it is done.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".local"
VALUES = ROOT / "tests" / "fixtures" / "studio" / "values.json"
RUNNER = ROOT / "fea" / "tools" / "run_coupon.py"
COMPARISON = ROOT / "tests" / "fixtures" / "abaqus" / "differs.json"
UPLOAD_DOCUMENT = ROOT / "docs" / "models" / "upload.py"
REPORT = ROOT / "tests" / "fixtures" / "report" / "wing-report.json"


def cache() -> Path:
    """Where Tectonic keeps its bundle files on Linux: `tectonic` under $XDG_CACHE_HOME or ~/.cache (Tectonic 0.17 writes the
    lowercase name there; the capitalised one is checked too, as a later release may use it)."""
    root = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return next((root / name for name in ("tectonic", "Tectonic") if (root / name).is_dir()), root / "tectonic")


def size(folder: Path) -> int:
    return sum(path.stat().st_size for path in folder.rglob("*") if path.is_file()) if folder.is_dir() else 0


def main() -> None:
    if shutil.which("tectonic") is None:
        raise SystemExit("tectonic is not on PATH")
    if LOCAL.exists():
        raise SystemExit(f"{LOCAL} exists: this script is for the image build, where it does not; it would delete that folder")
    for kept in (VALUES, COMPARISON, REPORT):
        if not kept.is_file():
            raise SystemExit(f"{kept} is missing: .dockerignore must keep this file of tests/ in the build context")
    try:
        subprocess.run([sys.executable, str(RUNNER), str(VALUES), "--run-by", "image build"], cwd=ROOT, check=True)
        pdfs = sorted((LOCAL / "fea").glob("*/documents/*/*.pdf"))
        if len(pdfs) != 1 or pdfs[0].stat().st_size == 0:
            raise SystemExit(f"expected one coupon PDF under {LOCAL / 'fea'}, found {[p.name for p in pdfs]}")
        with tempfile.TemporaryDirectory() as folder:  # the document of a model sent from Abaqus, from the public comparison
            subprocess.run([sys.executable, str(UPLOAD_DOCUMENT), str(COMPARISON), "--out", folder], cwd=ROOT, check=True)
            made = Path(folder) / "comparison.pdf"
            if not made.is_file() or made.stat().st_size == 0:
                raise SystemExit(f"{UPLOAD_DOCUMENT.name} wrote no PDF from {COMPARISON.name}")
            print(f"warm-tectonic: the document of an upload is {made.stat().st_size} bytes")
        with tempfile.TemporaryDirectory() as folder:  # a project's report as the Report agent's PDF (ADR-0192 amendment 5)
            subprocess.run(["uv", "run", "--project", "api", "python", "-m", "anisotropy_api.report_document", str(REPORT), "--out", folder],
                           cwd=ROOT, check=True)
            made = Path(folder) / "report.pdf"
            if not made.is_file() or made.stat().st_size == 0:
                raise SystemExit(f"the Report agent's document wrote no PDF from {REPORT.name}")
        print(f"warm-tectonic: {pdfs[0].name} is {pdfs[0].stat().st_size} bytes; the cache at {cache()} holds {size(cache()) / 1e6:.0f} MB")
    finally:
        shutil.rmtree(LOCAL, ignore_errors=True)


if __name__ == "__main__":
    main()
