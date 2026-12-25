"""The part setup's own check (`fea/src/anisotropy_fea/part_setup.py`, ADR-0168) run in this process, in the API's environment with
no fea environment: for the API's tests of the part's planner (`api/tests/part_check.py`) and for the real-model run's part reader
(`scripts/assistant-live.py`, ADR-0121 amendment 12). The check reads only the engine, so it is loaded from its file as a module of its
own name. The hosted API never calls this: its routes check a setup in a process of the fea package's own (`LiveSolver`)."""

from __future__ import annotations

import importlib.util
import sys
from functools import cache
from pathlib import Path
from types import ModuleType

from anisotropy_api import part_planner

ROOT = Path(__file__).resolve().parents[1]
CHECK_FILE = ROOT / "fea" / "src" / "anisotropy_fea" / "part_setup.py"
MODULE = "part_setup_under_test"


@cache
def check_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location(MODULE, CHECK_FILE)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # its dataclasses look their module up by name
    spec.loader.exec_module(module)
    return module


def checker(part_map: dict, setup: dict, damaged: dict | None = None) -> dict:
    """The setup's check as the planner calls it (`part_planner.Checker`): the check, or CheckRefused in the check's words. A damaged part
    asked for on the setup (ADR-0237) is taken as read: its own reader needs the fea package's solver, which this environment has not
    (`api/tests/test_part_damages_api.py` runs it with the real tools)."""
    module = check_module()
    try:
        check = module.check_part_setup(part_map, setup)
    except module.PartSetupRefused as exc:
        raise part_planner.CheckRefused(str(exc)) from exc
    return check if damaged is None else {**check, "damaged": {"state": "read"}}
