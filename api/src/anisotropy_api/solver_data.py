"""Places, requests that name them and solver runs, written and read as rows (ADR-0252, migration 0047).

- `write_places` puts a library design's places down as our part reader states them, over what the table held of that design.
- `keep_request` saves what an engineer wrote with the places they clicked. Only our own team's, or a customer's whose yes is recorded with
  its time: without one it saves nothing and answers None, and the table refuses such a row too. No route calls it yet.
- `write_runs` saves the records `anisotropy_fea.made_runs` makes. A run already held is left as it is; one of the same id with other
  numbers, past their last digits, is refused, since the same request to the same code must answer the same.

`main` loads files of places and runs into a database whose host is named on the command line, so that no set lands in another one."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from .records import PLACE_UNITS, PlaceRequestRow, PlaceRow, SolverRunRow
from .settings import DATABASE_VARIABLE, sqlalchemy_url

RUN_SCHEMA = "anisotropy.made-run.v1"
PLACE_KEYS = {"is", "wall", "id", "size", "centre_mm"}
SAME = ("state", "movement_mm", "along_load_mm", "strength_ratio", "strength_away_ratio", "settled")  # what two makings of one run must agree on
LAST_DIGITS = 1e-4  # and how near, of the value: another machine or shell numbers the mesh otherwise, which moved a strength by 0.004 %
AT_ONCE = 100


class DataRefused(ValueError):
    """What was handed over is not a place, a request or a run these tables hold."""


def place_values(place: dict[str, Any]) -> dict[str, Any]:
    """A place as it is stated everywhere, `{"is", "wall", "id", "size", "centre_mm"}`, as its row's columns."""
    if set(place) != PLACE_KEYS or place["is"] not in PLACE_UNITS:
        raise DataRefused("a place states is (wall, edge, hole or corner), wall, id, size and centre_mm, and nothing else")
    x, y, z = place["centre_mm"]
    return {"kind": place["is"], "wall": place["wall"], "place": place["id"], "size": place["size"], "size_unit": PLACE_UNITS[place["is"]],
            "centre_x_mm": x, "centre_y_mm": y, "centre_z_mm": z}


def write_places(engine: Engine, design_id: str, places: list[dict], now: dt.datetime) -> int:
    """A library design's places, over what the table held of it."""
    rows = [PlaceRow(design_id=design_id, read_at=now, **place_values(place)) for place in places]
    with Session(engine) as session:
        session.execute(delete(PlaceRow).where(PlaceRow.design_id == design_id))
        session.add_all(rows)
        session.commit()
    return len(places)


def keep_request(engine: Engine, project_id: uuid.UUID, written: str, picks: list[dict], *, of_team: bool, yes_at: dt.datetime | None,
                 now: dt.datetime, plan: dict | None = None, approved: bool | None = None) -> uuid.UUID | None:
    """The request saved and its id, or None with nothing saved: a customer's with no recorded yes, or with one given after `now`.
    `written` is the message as typed, not the sentence a plan gives back with the places written into it; `picks` are the page's, in
    the order they were clicked, and one place may stand in them twice."""
    if not of_team and (yes_at is None or yes_at > now):
        return None
    row = PlaceRequestRow(id=uuid.uuid4(), project_id=project_id, written=written, picks=picks, plan=plan, approved=approved,
                          whose="team" if of_team else "customer", yes_at=None if of_team else yes_at, asked_at=now)
    with Session(engine) as session:
        session.add(row)
        session.commit()
        return row.id


def run_values(record: dict[str, Any], now: dt.datetime) -> dict[str, Any]:
    """A made run's record as its row's columns."""
    if record.get("schema") != RUN_SCHEMA:
        raise DataRefused(f"a run states the schema {RUN_SCHEMA}")
    part, hand, setup = record.get("part") or {}, record.get("by_hand") or {}, record.get("setup")
    coarse, fine, third = [*(record.get("meshes") or []), {}, {}, {}][:3]  # a third only where a strength away from the peaks was tried on it
    plies = record["plies"]
    materials = {ply["material"] for ply in plies}
    if len(materials) != 1:
        raise DataRefused("a run's plies are of one material")
    load = (setup or {}).get("loads", [{}])[0]
    force = load.get("force_N") or (None, None, None)
    kept = None if setup is None else {**setup, "regions": [{k: v for k, v in region.items() if k != "plies"} for region in setup["regions"]]}
    same = ("id", "made_by", "seed", "number", "sizes", "layup", "way", "state", "why_not", "settled", "movement_mm", "movement_change", "along_load_mm",
            "small_movement", "shear_share", "strength_ratio", "strength_why", "strength_away_ratio", "strength_away_change",
            "strength_away_why", "small_at_strength", "failure_mode", "buckling_not_checked", "seconds")
    return {**{key: record.get(key) for key in same}, "design_id": record["design"], "part_kind": part.get("kind"), "walls": part.get("walls"),
            "holes": part.get("holes"), "longest_mm": part.get("longest_mm"), "area_mm2": part.get("area_mm2"), "sizes_changed": record["changed"],
            "material": materials.pop(), "plies": len(plies), "laminate_mm": round(sum(ply["thickness_mm"] for ply in plies), 6),
            "stack": [{"angle_degrees": ply["angle_degrees"], "thickness_mm": ply["thickness_mm"]} for ply in plies],
            "straight_pull": bool(record.get("straight_pull")), "force_x_n": force[0], "force_y_n": force[1], "force_z_n": force[2],
            "pressure_kpa": load.get("pressure_kPa"), "held_at": record.get("held_at") or [], "loaded_at": record.get("loaded_at") or [], "setup": kept,
            "hand_along_load_mm": hand.get("along_load_mm"), "hand_strength_ratio": hand.get("strength_ratio"),
            "coarse_element_mm": coarse.get("element_mm"), "fine_element_mm": fine.get("element_mm"), "coarse_elements": coarse.get("elements"),
            "fine_elements": fine.get("elements"), "third_element_mm": third.get("element_mm"), "third_elements": third.get("elements"), "checks": record.get("checks") or [], "solver": record["solver"]["name"],
            "solver_version": record["solver"]["version"], "code_commit": record.get("commit"), "saved_at": now}


def _alike(held: Any, made: Any) -> bool:
    if isinstance(held, float) and isinstance(made, (int, float)):
        return math.isclose(held, made, rel_tol=LAST_DIGITS)
    return held == made


def write_runs(engine: Engine, records: list[dict], now: dt.datetime) -> int:
    """The runs saved that the table did not hold yet, all of them or none; how many."""
    rows = [run_values(record, now) for record in records]
    with Session(engine) as session:
        held = {row.id: row for row in session.scalars(select(SolverRunRow).where(SolverRunRow.id.in_([row["id"] for row in rows])))}
        for row in rows:
            other = held.get(row["id"])
            if other is not None and any(not _alike(getattr(other, key), row[key]) for key in SAME):
                raise DataRefused(f"run {row['number']} is held with other numbers under the same id: the same request answered twice differently")
        fresh = [row for row in rows if row["id"] not in held]
        for start in range(0, len(fresh), AT_ONCE):
            session.execute(insert(SolverRunRow), fresh[start:start + AT_ONCE])
        session.commit()
    return len(fresh)


def counts(engine: Engine) -> dict[str, int]:
    """How many runs the table holds, and of them how many are solved, settled and with a strength of their own or one away from
    every peak."""
    with Session(engine) as session:
        total, solved, settled, strong, away = session.execute(select(
            func.count(), func.count().filter(SolverRunRow.state == "solved"), func.count().filter(SolverRunRow.settled),
            func.count(SolverRunRow.strength_ratio), func.count(SolverRunRow.strength_away_ratio)).select_from(SolverRunRow)).one()
    return {"runs": total, "solved": solved, "settled": settled, "strength_known": strong, "strength_away_known": away}


def _lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m anisotropy_api.solver_data", description=f"Load places and made runs into {DATABASE_VARIABLE}'s database.")
    parser.add_argument("--host", required=True, help=f"the host {DATABASE_VARIABLE} must name: another one is refused")
    parser.add_argument("--places", type=Path, help='a file of lines {"design": id, "places": [...]}')
    parser.add_argument("--runs", type=Path, help="a file of made runs, a record a line")
    args = parser.parse_args(argv)
    url = sqlalchemy_url(os.environ.get(DATABASE_VARIABLE, "").strip(), DATABASE_VARIABLE)
    host = make_url(url).host
    if host != args.host:
        parser.error(f"{DATABASE_VARIABLE} names the host {host}, not {args.host}")
    engine, now = create_engine(url), dt.datetime.now(dt.timezone.utc)
    if args.places:
        print(sum(write_places(engine, line["design"], line["places"], now) for line in _lines(args.places)), "places written")
    if args.runs:
        print(write_runs(engine, _lines(args.runs), now), "runs written;", counts(engine))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
