"""A solved part's job in one record of derived numbers: what kind of part it was, which mesh answered it, and where its seconds
went (ADR-0170 amendment 4).

The record is what a later job can learn from: given a part like this one, which element size settled its answer and how long each
piece took. It holds counts, ratios and sizes only. It names no material, no wall, no region and no point, and holds no coordinate
or stress, so a part cannot be drawn back from it. `record_of` reads the part map, the setup and the answer the job has already
written; it solves nothing and changes nothing in them."""

from __future__ import annotations

import math

from .factoring import chosen

SCHEMA = "anisotropy.part-job-record.v1"
ANGLES = (0, 45, 90)  # the families a ply's angle is counted in, by size (-45 with 45); any other angle is "other"
SAME_ANGLE = 0.5  # degrees


def family(angle: float) -> str:
    """The family of a ply's angle: 0, 45 (either sign), 90, or other."""
    size = abs(float(angle)) % 180.0
    size = 180.0 - size if size > 90.0 else size
    return next((str(a) for a in ANGLES if abs(size - a) <= SAME_ANGLE), "other")


def layup_of(regions: list[dict]) -> dict:
    """The setup's layups in numbers: how many plies and how thick the thinnest and the thickest region are, each angle family's
    share of all the plies' thickness, and whether every region's stack mirrors about its middle."""
    stacks = [[(float(p["angle_degrees"]), float(p["thickness_mm"])) for p in region.get("plies", [])] for region in regions]
    stacks = [stack for stack in stacks if stack]
    if not stacks:
        return {"regions": len(regions)}
    thick = [sum(t for _, t in stack) for stack in stacks]
    share = {name: 0.0 for name in (*map(str, ANGLES), "other")}
    for stack in stacks:
        for angle, t in stack:
            share[family(angle)] += t
    whole = sum(thick)
    mirrored = all(all(abs(a - b) <= SAME_ANGLE and math.isclose(s, t, rel_tol=1e-9) for (a, s), (b, t) in zip(stack, reversed(stack)))
                   for stack in stacks)
    return {"regions": len(regions), "plies_least": min(map(len, stacks)), "plies_most": max(map(len, stacks)),
            "thickness_least_mm": round(min(thick), 6), "thickness_most_mm": round(max(thick), 6),
            "angle_share": {name: round(value / whole, 4) for name, value in share.items()}, "symmetric": mirrored}


def shape_of(part_map: dict) -> dict:
    """The part's shape in numbers: its kind as the reader called it, how many walls, how many of them flat, how many joins and at
    which angles, how many holes, its longest size and the narrowest span of any wall."""
    walls = part_map.get("walls", [])
    spans = [min(float(v) for v in wall["size_mm"]) for wall in walls if wall.get("size_mm")]
    sizes = [float(axis["size_mm"]) for axis in part_map.get("axes", []) if axis.get("size_mm")]
    joins = part_map.get("wall_joins", [])
    return {"kind": (part_map.get("kind") or {}).get("is"), "walls": len(walls),
            "flat_walls": sum((wall.get("shape") or {}).get("is") == "flat" for wall in walls),
            "joins": len(joins), "join_angles_degrees": sorted(round(float(j["angle_degrees"])) for j in joins if j.get("angle_degrees") is not None),
            "holes": sum(len(wall.get("holes", [])) for wall in walls),
            "longest_mm": round(max(sizes), 3) if sizes else None, "narrowest_span_mm": round(min(spans), 3) if spans else None,
            "area_mm2": round(sum(float(wall.get("area_mm2") or 0.0) for wall in walls), 1)}


def study_of(check: dict | None) -> dict | None:
    """The displacement study in numbers: each mesh judged (size, elements, seconds), whether it settled and the error left, the
    order it closed at, whether it ended on coarser meshes, and whether the corners were solved again."""
    if check is None:
        return None
    corners = check.get("corners") or {}
    return {"settled": check.get("settled"), "left": check.get("left"), "order": check.get("order"), "coarser": check.get("coarser"),
            "at_the_limit": check.get("at_the_limit"), "solves": len(check.get("solves") or check.get("meshes") or []),
            "meshes": [{"size_mm": m.get("size_mm"), "elements": m.get("elements"), "seconds": m.get("seconds")} for m in check.get("meshes", [])],
            "corners_solved_again": corners.get("solved_again"), "tie_share": corners.get("tie_share")}


def record_of(part_map: dict, setup: dict, answer: dict, timings: dict, asked_size_mm: float | None = None) -> dict:
    """The job's record: the part's shape, its layups, what held and loaded it (by kind), the mesh that answered and how it compares
    with the part (elements across the narrowest wall, element size over the laminate's thickness), the study, each check's verdict,
    the libraries that solved it and the seconds of each piece."""
    shape, layup, mesh = shape_of(part_map), layup_of(setup.get("regions", [])), answer.get("mesh") or {}
    size, span, thickness = mesh.get("element_size_mm"), shape.get("narrowest_span_mm"), layup.get("thickness_most_mm")
    over = lambda a, b: round(a / b, 4) if a and b else None  # noqa: E731
    checks = {c["name"]: c.get("passed") for c in answer.get("checks", []) if isinstance(c, dict) and "name" in c}
    study = next((c for c in answer.get("checks", []) if isinstance(c, dict) and c.get("name") == "displacement"), None)
    standing = answer.get("standing")
    return {
        "schema": SCHEMA,
        "part": shape,
        "layup": layup,
        "setup": {"supports": sorted(str(s.get("holds")) for s in setup.get("supports", [])),
                  "loads": sorted(str(load.get("is")) for load in setup.get("loads", [])),
                  "probes": len(setup.get("probes", [])), "criterion": setup.get("criterion"), "analysis": setup.get("analysis") or "static"},
        "ratios": {"span_over_thickness": over(span, thickness), "longest_over_span": over(shape.get("longest_mm"), span)},
        "mesh": {"element": mesh.get("element"), "asked_size_mm": asked_size_mm, "answered_size_mm": size, "elements": mesh.get("elements"),
                 "elements_across_narrowest": over(span, size), "size_over_thickness": over(size, thickness),
                 "poor_elements": (mesh.get("quality") or {}).get("poor")},
        "study": study_of(study),
        "checks": checks,
        "standing": standing.get("verdict") if isinstance(standing, dict) else None,
        "solver": {"name": (answer.get("solver") or {}).get("name"), "factors": chosen()},
        "seconds": answer.get("seconds"),
        "timings": dict(timings),
    }


def gathered(folder) -> list[dict]:
    """Every record under a folder of jobs' outcomes (each an `outcome.json` a job wrote), in the files' order: a done job's record
    as it stands. An outcome that cannot be read, did not end done or holds no record of this schema is passed over."""
    import json
    from pathlib import Path

    found = []
    for path in sorted(Path(folder).rglob("outcome.json")):
        try:
            outcome = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        record = outcome.get("record") if isinstance(outcome, dict) else None
        if isinstance(record, dict) and record.get("schema") == SCHEMA and outcome.get("status") == "done":
            found.append(record)
    return found


def main(argv: list[str] | None = None) -> int:
    import argparse
    import json
    from pathlib import Path

    parser = argparse.ArgumentParser(prog="python -m anisotropy_fea.part_record",
                                     description="Gather the records of the part jobs under a folder into one file, a record a line.")
    parser.add_argument("folder", type=Path, help="a folder of jobs, each with the outcome.json its job wrote")
    parser.add_argument("--out", type=Path, required=True, help="the file to write, JSON lines")
    args = parser.parse_args(argv)
    records = gathered(args.folder)
    args.out.write_text("".join(json.dumps(record, sort_keys=True) + "\n" for record in records), encoding="utf-8")
    print(f"{len(records)} records written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
