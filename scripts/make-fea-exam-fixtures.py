"""Writes tests/fixtures/part-page/exam-*.json, the FEA exam's setups on the skin panel and the API's reading of each (ADR-0186 amendment
3): each file holds the panel as the part page reads it (`read`, from skin-panel-surface.json), a setup that sets one trap (a part free
to turn, one held nowhere, a load on one point, a laminate too thick for a shell), and what POST /v1/part-readings answers for it, the
FEA agent's skills included. The MCP server's stand-in answers those readings to the exam's questions, so the questions meet what the
API says; fea/tests/test_part_reading.py and api/tests/test_specialists.py hold each file to the reader and the skills as they stand.

Run from the repository root, with the fea environment synced; the reading runs here through the API's own route and the real tool, in
a process of its own, as it does when hosted:

    uv run --project api python scripts/make-fea-exam-fixtures.py
"""
from __future__ import annotations

import copy
import json
import shutil
import sys
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from anisotropy_api.coupon_jobs import FEA, STUDIO
from anisotropy_api.live import LiveSolver
from anisotropy_api.main import PART_READINGS, app

OUT = Path("tests/fixtures/part-page")
PANEL = json.loads((OUT / "skin-panel-surface.json").read_text(encoding="utf-8"))
BASE = PANEL["setup"]  # [0/90]2s of IM7/8552, clamped at x = 0 and pulled 2000 N at x = 200


def setup(supports=None, loads=None, plies=None, pieces=None) -> dict:
    made = copy.deepcopy(BASE)
    if pieces is not None:
        made["pieces"] = pieces
    if supports is not None:
        made["supports"] = supports
    if loads is not None:
        made["loads"] = loads
    if plies is not None:
        made["regions"][0]["plies"] = plies
    return made


PINNED = [{"id": "S1", "on": [{"edge": "E4", "wall": "W1"}], "holds": "pinned"}]
PUSHED = [{"id": "L1", "is": "edge force", "on": [{"edge": "E2", "wall": "W1"}], "force_N": [0.0, 0.0, -50.0]}]
POINT = [{"id": "L1", "is": "point force", "wall": "W1", "force_N": [0.0, 0.0, -200.0], "at_mm": [100.0, 40.0, 0.0]}]
BOLTED = [{"id": "C1", "name": "Clamp pad", "wall": "W1", "edge": "E4", "within_mm": [[-1.0, 20.0, -1.0], [1.0, 60.0, 1.0]]},
          {"id": "C2", "wall": "W1", "hole": "H2", "within_mm": [[150.0, 0.0, -1.0], [200.0, 80.0, 1.0]]}]  # ADR-0187
ROLLERS = [{"id": "S1", "on": [{"edge": "E4", "wall": "W1"}, {"edge": "E2", "wall": "W1"}], "holds": "held", "freedoms": ["z"]}]  # ADR-0193
PRESSED = [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 20.0, "pushes_on": "side_a"}]
PUSHED_DOWN = [{"id": "S1", "on": [{"edge": "E4", "wall": "W1"}], "holds": "clamped"},
               {"id": "S2", "on": [{"edge": "E2", "wall": "W1"}], "holds": "held", "freedoms": ["z"], "moves_mm": [0.0, 0.0, -2.0]}]  # am. 2
BENT = [{"id": "L1", "is": "edge moment", "on": [{"edge": "E2", "wall": "W1"}], "moment_N_mm": [0.0, 5000.0, 0.0]}]  # ADR-0193 am. 3
WEIGHT = [{"id": "L1", "is": "acceleration", "on": ["W1"], "acceleration_m_s2": [0.0, 0.0, -9.81]}]  # ADR-0193 amendment 1
THICK = [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": 0.5} for a in [0.0, 90.0] * 8 + [90.0, 0.0] * 8]  # 16 mm
CASES = {
    "exam-panel-sound": ("clamped at x = 0 and pulled 2000 N at x = 200, as the page holds it: held, nothing stops the solve, each hole "
                         "ringed with 64 elements by the solve", setup()),
    "exam-panel-pinned": ("pinned along its x = 0 edge and pushed down 50 N at the far edge: free to turn about the pinned edge",
                          setup(supports=PINNED, loads=PUSHED)),
    "exam-panel-unheld": ("held nowhere and pulled 2000 N along its length: free to move every way", setup(supports=[])),
    "exam-panel-point": ("clamped at x = 0 and pushed down 200 N at one point in its middle: a load on one point",
                         setup(loads=POINT)),
    "exam-panel-bolted": ("clamped on the middle 40 mm of its x = 0 edge and pulled 3000 N by a bolt bearing on the far half of its 16 mm "
                          "hole: two pieces (ADR-0187)",
                          setup(supports=[{"id": "S1", "on": [{"piece": "C1"}], "holds": "clamped"}],
                                loads=[{"id": "L1", "is": "edge force", "on": [{"piece": "C2"}], "force_N": [3000.0, 0.0, 0.0]}],
                                pieces=BOLTED)),
    "exam-panel-rollers": ("resting on rollers along both its x = 0 and x = 200 edges, each held in z alone, under 20 kPa: free to slide "
                           "in its own plane (ADR-0193)", setup(supports=ROLLERS, loads=PRESSED)),
    "exam-panel-weight": ("clamped at x = 0 and loaded by its own weight alone, gravity along -z: the weight is each wall's mass per area "
                          "times its area (ADR-0193 amendment 1)", setup(loads=WEIGHT)),
    "exam-panel-pushed": ("clamped at x = 0 and its x = 200 edge pushed down 2 mm, with no load stated: a support that moves its edges "
                          "is the load (ADR-0193 amendment 2)", setup(supports=PUSHED_DOWN, loads=[])),
    "exam-panel-bent": ("clamped at x = 0 and bent by a 5000 N mm moment about y on its x = 200 edge: a couple, no force (ADR-0193 "
                        "amendment 3)", setup(loads=BENT)),
    "exam-panel-thick": ("32 plies of 0.5 mm, 16 mm on its 80 mm width, clamped and pulled as the page's: too thick for a shell",
                         setup(plies=THICK)),
}


def main() -> int:
    folder = Path(tempfile.mkdtemp())
    uv = shutil.which("uv")
    if uv is None:
        print("uv is not on PATH", file=sys.stderr)
        return 2
    live = LiveSolver([uv, "run", "--project", str(FEA), "--no-sync", "python", str(STUDIO), "--root", str(folder / "c")], folder / "live", 1,
                      timeout_s=120.0, wait_s=120.0)
    app.state.live, app.state.settings = live, None
    client = TestClient(app, headers={"X-Anisotropy-Actor": "browser"})
    try:
        for name, (about, stated) in CASES.items():
            answer = client.post(PART_READINGS, json={"part_map": PANEL["read"]["map"], "setup": stated})
            body = answer.json()
            if answer.status_code != 200 or body.get("state") != "read":
                print(f"{name}: {answer.status_code} {answer.text[:300]}", file=sys.stderr)
                return 1
            body.update(run_id=None, seconds=None)  # nothing of the run that read it
            written = {"about": f"The FEA exam's skin panel {about} (ADR-0186 amendment 3); written by scripts/make-fea-exam-fixtures.py "
                                "from the API's own route and the real reader; write it again when the reading or the skills change",
                       "read": PANEL["read"], "setup": stated, "reading": body}
            (OUT / f"{name}.json").write_text(json.dumps(written, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"{name}: {body['reading']['situations']} -> {[s['name'] for s in body['reading']['skills']]}")
    finally:
        live.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
