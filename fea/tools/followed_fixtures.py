"""Write `tests/fixtures/studio-followed/` again from its rows: the clamped plate the page's nonlinear-geometry tests read (ADR-0142).

    uv run python tools/followed_fixtures.py ../tests/fixtures/studio-followed/page-values.json --out ../tests/fixtures/studio-followed

The rows are the plate as the studio's page sends them (`"input": "plate"`). `tools/run_coupon.py` runs them in full, every test offered
and no PDF, in a coupons' folder made for the purpose and removed after (`ANISOTROPY_COUPONS_ROOT`), so nothing in this machine's
.local/fea is read or changed; CalculiX is needed, as for any run. Copied from the run as it wrote them: checklist.json, preview.json and
values.json (its run/studio/), linear-fields.json and linear-explanation.json (our kernel's linear answer with CalculiX's check beside
it, run/kernel/), fields.json and explanation.json (the shape followed by CalculiX, run/followed/). The same rows with every pressure
fifty times larger are run again, and the units, labels, coupon and summary of that run's followed fields are failing-summary.json: a
ply reaches its limit on the way. Every number is the package's; the followed solves' seconds (`summary.followed.seconds`) are this
machine's.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
RUN_BY = "fea/tools/followed_fixtures.py"
FAILING_TIMES = 50  # the failing plate's pressure, in times the rows' own (ADR-0142: 1.5 MPa beside 0.03 MPa)
FAILING_KEYS = ("units", "labels", "coupon", "summary")  # what the page's tests read of the failing plate's fields
COPIED = {  # each file of the fixture: where the run wrote it under its run/ folder, {stem} the coupon's designation
    "checklist.json": "studio/checklist.json",
    "preview.json": "studio/preview.json",
    "values.json": "studio/values.json",
    "linear-fields.json": "kernel/{stem}-fields.json",
    "linear-explanation.json": "kernel/{stem}-explanation.json",
    "fields.json": "followed/{stem}-fields.json",
    "explanation.json": "followed/{stem}-explanation.json",
}


def failing_rows(rows: dict) -> dict:
    """The same rows with every pressure FAILING_TIMES larger."""
    loads = [{**load, "pressure": load["pressure"] * FAILING_TIMES} if load.get("pressure") is not None else load for load in rows["loads"]]
    return {**rows, "loads": loads}


def run(rows: dict, folder: Path) -> tuple[Path, str]:
    """One full run of the rows in a coupons' folder of its own; returns the attempt's run/ folder and the coupon's designation."""
    root = folder / "coupons"
    root.mkdir(parents=True)
    source = folder / "values.json"
    source.write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    environment = {**os.environ, "ANISOTROPY_COUPONS_ROOT": str(root)}
    subprocess.run([sys.executable, str(TOOLS / "run_coupon.py"), str(source), "--run-by", RUN_BY, "--no-pdf", "--every-test"],
                   cwd=TOOLS.parent, env=environment, check=True)
    runs = sorted(root.glob("*/ours/runs/attempt-*/run"))
    if len(runs) != 1:
        sys.exit(f"followed_fixtures: one attempt expected in {root}, found {len(runs)}")
    return runs[0], runs[0].parents[3].name


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("values", type=Path, help="the plate's rows as the page sends them")
    parser.add_argument("--out", type=Path, required=True, help="the fixture's folder")
    args = parser.parse_args()
    rows = json.loads(args.values.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="followed-fixtures-") as scratch:
        made, stem = run(rows, Path(scratch) / "plate")
        failed, _ = run(failing_rows(rows), Path(scratch) / "failing")
        args.out.mkdir(parents=True, exist_ok=True)
        for name, written in COPIED.items():
            shutil.copyfile(made / written.format(stem=stem), args.out / name)
        fields = json.loads((failed / COPIED["fields.json"].format(stem=stem)).read_text(encoding="utf-8"))
        summary = json.dumps({key: fields[key] for key in FAILING_KEYS}, indent=1) + "\n"
        (args.out / "failing-summary.json").write_text(summary, encoding="utf-8", newline="\n")
    print(f"written {', '.join(COPIED)} and failing-summary.json in {args.out}")


if __name__ == "__main__":
    main()
