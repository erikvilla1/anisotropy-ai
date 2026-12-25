"""The part agent's tests' own setup check and maps (ADR-0171).

The setup's check (`fea/src/anisotropy_fea/part_setup.py`, ADR-0168) reads only the engine, so these tests load it from its file, as a
module of its own name, and run the real check with no fea environment: in this process for the planner's checks (`checker`, from
`scripts/part_setup_check.py`, which the real-model run's part reader uses too, ADR-0121 amendment 12), and in a process of its own
behind the route's `LiveSolver` (`STAND_IN`, which plays the studio tool's `part-setup` as `fea/tools/studio_tool.py` does). The maps
are those `tests/fixtures/part-agent/` keeps of the fea test library's public parts, held to the reader's own by
`fea/tests/test_part_map.py`.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAPS = ROOT / "tests" / "fixtures" / "part-agent"
PAGES = ROOT / "tests" / "fixtures" / "part-page"
EMPTY = {"schema": "anisotropy.part-setup.v1", "regions": [], "supports": [], "loads": []}


def _shared():
    """`scripts/part_setup_check.py`, loaded from its file as the API's tests load a script (`test_check_hosted.py`), once."""
    if "part_setup_check" not in sys.modules:
        spec = importlib.util.spec_from_file_location("part_setup_check", ROOT / "scripts" / "part_setup_check.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
    return sys.modules["part_setup_check"]


CHECK_FILE, check_module, checker = _shared().CHECK_FILE, _shared().check_module, _shared().checker


def part_map(name: str) -> dict:
    return json.loads((MAPS / f"{name}.json").read_text(encoding="utf-8"))


def empty() -> dict:
    return json.loads(json.dumps(EMPTY))


def page_setup(name: str) -> dict:
    """The setup the part page's fixture of that name holds (`tests/fixtures/part-page/`, the setup a plan's approval left on its part),
    as a bank question's `setup` names it."""
    return json.loads((PAGES / f"{name}.json").read_text(encoding="utf-8"))["setup"]


STAND_IN = r'''
"""A stand-in for fea/tools/studio_tool.py part-setup: the setup's own check, loaded from its file, run as the tool runs it. Each request
it is given is added to the file the tests read."""
import argparse, importlib.util, json, pathlib, sys

parser = argparse.ArgumentParser()
parser.add_argument("--root")
parser.add_argument("--every-test", action="store_true")
commands = parser.add_subparsers(dest="command", required=True)
p = commands.add_parser("part-setup"); p.add_argument("request"); p.add_argument("--out", required=True); p.add_argument("--limit-s")
args = parser.parse_args()
spec = importlib.util.spec_from_file_location("part_setup_under_test", CHECK_FILE)
check = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = check
spec.loader.exec_module(check)
data = pathlib.Path(args.request).read_bytes()
with open(SEEN, "a", encoding="utf-8") as seen:
    seen.write(data.decode("utf-8") + "\n")
out = pathlib.Path(args.out)
out.mkdir(parents=True)
try:
    part_map, setup, _, _, damaged = check.read_request_with_run(data)
    checked = check.check_part_setup(part_map, setup)
    answer = {"state": checked["state"], "check": checked}
    if damaged is not None and checked["state"] == "ready":  # what the damaged part's own reader finds is `test_part_damages_api.py`'s
        answer["damaged"] = {"state": "read", "wall": damaged["damage"]["wall"]}
except check.PartSetupRefused as exc:
    answer = {"state": "refused", "problem": str(exc)}
(out / "part-setup.json").write_text(json.dumps(answer), encoding="utf-8")
'''


def stand_in(folder: Path) -> tuple[Path, Path]:
    """The stand-in written in a folder, and the file of the requests it is given."""
    seen = folder / "part-setup-seen.jsonl"
    script = folder / "part_setup_stand_in.py"
    script.write_text(STAND_IN.replace("CHECK_FILE", repr(str(CHECK_FILE)), 1).replace("SEEN", repr(str(seen)), 1), encoding="utf-8")
    return script, seen


def seen(path: Path) -> list[dict]:
    """The requests the stand-in was given, in order."""
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []
