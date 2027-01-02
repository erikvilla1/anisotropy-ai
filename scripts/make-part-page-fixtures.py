"""Writes tests/fixtures/part-page/*.json, the part page's browser test's answers of the part routes (ADR-0172), from a running API and
the fea test library's public parts: the product's example wing and the skin panel (fea/tests/part_library.py), never a customer's part.

    POST /v1/part-maps    the map and its drawing (ADR-0167 amendment 3)
    POST /v1/part-solves  the solve started, then GET as it is polled until it ends (ADR-0170)

The setups solved are those the plans' approvals left in the API's own contract (tests/fixtures/planner/part-approve*.json, written by
api/tests/test_part_plans_api.py), so the page's test plans, approves and solves one part from end to end. Run from the repository root
with the API on port 8781 (records off is enough) and the STEP files written by the library into a folder:

    python scripts/make-part-page-fixtures.py <folder with product-wing.step and skin-panel-surface.step>

The wing's solve takes a few minutes at its default element size.

With `--repairs` it writes the repair's answers instead (ADR-0172 amendment 3, ADR-0176): the wing's approved repair
(tests/fixtures/planner/part-approve-repair-wing.json) started on POST /v1/part-repairs and polled until it ends, at the plan's 0.5 kPa
(part-repair-wing-running.json and -done.json) and again at 8 kPa (-past.json), and the repair page's hand calculation of the done
repair's file on POST /v1/repairs/analyze (-analyze.json). Each repair is one solve of the wing, about three minutes here.

    python scripts/make-part-page-fixtures.py <folder with product-wing.step> --repairs

With `--field` it writes the library's angle (two walls meeting at a corner, `angle-surfaces`) clamped along the base's far edge and
pushed along the upright's top, solved with the values by element its job keeps (ADR-0223): the map, the setup, the solve as the page
polls it and the field GET /v1/part-solves/{id}/field answers, one file (angle-field.json), so the page's colours and its answer card
come from the same solve. The smallest of the library's parts drawn as surfaces, with no hole; its field is still most of a megabyte
(the skin panel's would be two).

    python scripts/make-part-page-fixtures.py <folder with angle-surfaces.step> --field

With `--study` it writes a study of a size (ADR-0224) on the design library's flat wing rib (library/designs/flat-wing-rib.json, a
design of our own): the rib drawn from its description, read, pinned at its two spar holes and pushed up along its upper and lower
edges, its lightening holes studied from 20 to 40 mm against the rules, solved as the page polls it at a 5 mm element size, with each
shown sample's values by element and the last one's as GET /v1/part-solves/{id}/field?sample=n answers them, the design as GET
/v1/designs/{id} answers it and the rib drawn again at the size picked as POST /v1/part-redrawings answers it, one file (rib-study.json). It needs no STEP file.

    python scripts/make-part-page-fixtures.py --study

With `--drawn` it writes what a hole picked on the design library's flat wing rib is named and changed from (ADR-0172 amendment 13):
the rib drawn from its description with what each move became (POST /v1/part-drawings, its file left out), the drawn file read as the
page reads it (POST /v1/part-maps, with the drawing's holes, edges and corners, ADR-0167 amendment 18), and the rib drawn again with its
lightening holes 25 mm across (POST /v1/part-redrawings, kept to what the page reads of it), one file (flat-wing-rib-drawn.json). It
needs no STEP file.

    python scripts/make-part-page-fixtures.py --drawn

With `--references` it writes what the part's chat is answered from for a question of rules or theory (ADR-0127 amendment 1): POST
/v1/workspace/theory-sections with `about` "part", as the page asks it, for the bank's questions of the pages and one the pages do not
cover (part-references.json). It needs no STEP file; `--api` names another address of the API.

    python scripts/make-part-page-fixtures.py --references --api http://127.0.0.1:8783

With `--damage` it writes a damaged part (ADR-0237): the skin panel with its damage as the plan's approval left it
(tests/fixtures/planner/part-approve-damage.json), solved undamaged, damaged and with a step patch as the page polls it, with the values
by element of the damaged and the repaired state as GET /v1/part-damages/{id}/field answers them (part-damage.json); and a plate stated
in inches with the damage right through it and nothing said of the patch, its answer alone (part-damage-inches.json).

plate-surface.step is one flat face, 609.6 by 406.4 mm, its corner at the origin.

    python scripts/make-part-page-fixtures.py <folder with skin-panel-surface.step and plate-surface.step> --damage
"""
import base64
import json
import sys
import time
import urllib.request
from pathlib import Path

API = "http://127.0.0.1:8781"
OUT = Path("tests/fixtures/part-page")
PLANNER = Path("tests/fixtures/planner")
OPEN = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # a local API: never through the proxy
H = {"Content-Type": "application/json", "X-Anisotropy-Actor": "browser"}
PARTS = {"product-wing": "part-approve.json", "skin-panel-surface": "part-approve-answered.json"}


def asked(method, path, body=None):
    request = urllib.request.Request(f"{API}{path}", data=None if body is None else json.dumps(body).encode(), headers=H, method=method)
    with OPEN.open(request, timeout=600) as found:
        return found.status, dict(found.headers), json.load(found)


def main(folder: Path) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, approval in PARTS.items():
        step = base64.b64encode((folder / f"{name}.step").read_bytes()).decode()
        _, _, read = asked("POST", "/v1/part-maps", {"file_base64": step})
        read["run_id"] = None
        setup = json.loads((PLANNER / approval).read_text(encoding="utf-8"))["setup"]
        status, headers, started = asked("POST", "/v1/part-solves", {"file_base64": step, "part_map": read["map"], "setup": setup})
        assert status == 202, started
        polls, seen = [started], {(started["state"], started.get("stage"))}
        while polls[-1]["state"] in ("queued", "running"):
            time.sleep(2)
            _, _, now = asked("GET", headers["location"])
            if (now["state"], now.get("stage")) not in seen or now["state"] not in ("queued", "running"):
                seen.add((now["state"], now.get("stage")))
                polls.append(now)
        for poll in polls:
            poll["run_id"] = None
        about = ("Answers of the API for the part page's browser test (ADR-0172), from the fea test library's public part "
                 f"{name}; written by scripts/make-part-page-fixtures.py from a running API; write them again when its answers change")
        with open(OUT / f"{name}.json", "w", encoding="utf-8", newline="\n") as f:
            # one line: the drawing's numbers one to a line would make the file five times larger
            json.dump({"about": about, "read": read, "setup": setup, "polls": polls}, f, ensure_ascii=False, separators=(",", ":"))
            f.write("\n")
        result = polls[-1].get("result") or {}
        print(name, read["state"], read["drawing"]["triangles"], [(p["state"], p.get("stage")) for p in polls],
              result.get("mesh"), polls[-1].get("problem"))


def field(folder: Path) -> None:
    """The angle solved as the page polls it, and the field its job wrote, read as the page reads it."""
    name = "angle-surfaces"
    step = base64.b64encode((folder / f"{name}.step").read_bytes()).decode()
    _, _, read = asked("POST", "/v1/part-maps", {"file_base64": step})
    read["run_id"] = None
    base, upright = read["map"]["walls"]
    far = max(base["edges"], key=lambda e: e["centre_mm"][0])  # the base's edge away from the corner
    top = max(upright["edges"], key=lambda e: e["centre_mm"][2])  # the upright's top
    setup = {"schema": "anisotropy.part-setup.v1",
             "regions": [{"id": "R1", "name": "Angle", "walls": [base["id"], upright["id"]], "zero_degrees": [0, 1, 0],
                          "plies": [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": 0.18288} for a in (45, -45, 0, 90, 90, 0, -45, 45)]}],
             "supports": [{"id": "S1", "on": [{"wall": base["id"], "edge": far["id"]}], "holds": "clamped"}],
             "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": upright["id"], "edge": top["id"]}], "force_N": [2, 0, 0]}]}
    polls = polled({"file_base64": step, "part_map": read["map"], "setup": setup}, "/v1/part-solves")
    assert polls[-1]["state"] == "done", polls[-1]
    status, _, values = asked("GET", f"/v1/part-solves/{polls[-1]['job_id']}/field")
    assert status == 200, values
    about = ("Answers of the API for the part page's browser test of the values by element (ADR-0223), from the fea test library's public "
             f"part {name}; written by scripts/make-part-page-fixtures.py --field from a running API")
    with open(OUT / "angle-field.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump({"about": about, "read": read, "setup": setup, "polls": polls, "field": values}, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    result = polls[-1]["result"]
    print(result["mesh"]["elements"], result["walls"][0]["lowest_strength_ratio"], result["displacement"]["largest_mm"], values["left_out"])


def study() -> None:
    """The library's flat wing rib, its lightening holes studied as the page asks it, and each sample's field."""
    design = json.loads(Path("library/designs/flat-wing-rib.json").read_text(encoding="utf-8"))
    status, _, drawn = asked("POST", "/v1/part-drawings", {"description": design["recipe"]})
    assert status == 200 and drawn["state"] == "drawn", drawn
    step = drawn["file_base64"]
    _, _, read = asked("POST", "/v1/part-maps", {"file_base64": step})
    read["run_id"] = None
    wall = read["map"]["walls"][0]
    sizes = design["recipe"]["sizes"]
    hole = {name: min(wall["holes"], key=lambda h, x=sizes[name]: abs(h["centre_mm"][0] - x))["id"] for name in ("front_spar_at_mm", "rear_spar_at_mm")}
    upper = max(wall["edges"], key=lambda e: e["centre_mm"][1])
    lower = min(wall["edges"], key=lambda e: e["centre_mm"][1])
    setup = {"schema": "anisotropy.part-setup.v1", "analysis": "buckling",
             "regions": [{"id": "R1", "name": "Rib", "walls": [wall["id"]], "zero_degrees": [1, 0, 0],
                          "plies": [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": 0.18288} for a in (0, 45, -45, 90, 90, -45, 45, 0)]}],
             "pieces": [{"id": "C1", "name": "front spar hole", "wall": wall["id"], "hole": hole["front_spar_at_mm"]},
                        {"id": "C2", "name": "rear spar hole", "wall": wall["id"], "hole": hole["rear_spar_at_mm"]}],
             "supports": [{"id": "S1", "on": [{"piece": "C1"}], "holds": "pinned"}, {"id": "S2", "on": [{"piece": "C2"}], "holds": "pinned"}],
             "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": wall["id"], "edge": upper["id"]}], "force_N": [0, 300, 0]},
                       {"id": "L2", "is": "edge force", "on": [{"wall": wall["id"], "edge": lower["id"]}], "force_N": [0, 100, 0]}]}
    sweep = {"what": "size", "size": "hole_d_mm", "description": design["recipe"], "values": [20, 24, 28, 32, 36, 40],
             "rules": {"least_strength_ratio": 1, "least_buckling_factor": 1, "least_web_mm": 5}}
    polls = polled({"file_base64": step, "part_map": read["map"], "setup": setup, "element_size_mm": 5, "sweep": sweep}, "/v1/part-solves")
    assert polls[-1]["state"] == "done", polls[-1]
    found = polls[-1]["result"]["size_study"]
    fields = {}  # the shown sample's field and the last one solved: every field of the study would be three megabytes
    kept = {found["shown"] + 1, max(n for n, sample in enumerate(found["samples"], start=1) if sample["field"])}
    for n, sample in enumerate(found["samples"], start=1):
        if sample["field"] and n in kept:
            status, _, values = asked("GET", f"/v1/part-solves/{polls[-1]['job_id']}/field?sample={n}")
            assert status == 200, values
            fields[str(n)] = values
    _, _, named = asked("GET", f"/v1/designs/{design['id']}")
    # the pick taken: the rib drawn again at that size with the setup carried over, as POST /v1/part-redrawings answers it, kept to what the
    # page reads of it (the map and drawing it also answers are read again from the file, as the page does)
    pick = found["samples"][found["best"]]["value"]
    status, _, redrawn = asked("POST", "/v1/part-redrawings", {"description": design["recipe"], "sizes": {"hole_d_mm": pick}, "design": design["id"],
                                                               "part_map": read["map"], "setup": setup})
    assert status == 200 and redrawn["state"] == "drawn", redrawn
    redrawn = {key: redrawn[key] for key in ("state", "file_base64", "description", "setup", "not_found", "design")}
    about = ("Answers of the API for the part page's browser test of a study of a size (ADR-0224), from the design library's flat wing "
             "rib; written by scripts/make-part-page-fixtures.py --study from a running API")
    with open(OUT / "rib-study.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump({"about": about, "read": read, "setup": setup, "sweep": sweep, "polls": polls, "fields": fields, "design": named, "redrawn": redrawn},
                  f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    for sample in found["samples"]:
        print(sample["value"], sample["solved"], sample["passes"], sample["fails"], sample["problem"], sample["numbers"] and
              {k: sample["numbers"][k] for k in ("mass_g", "lowest_strength_ratio", "buckling_factor", "web_mm", "elements")})
    print("best", found["best"], "shown", found["shown"], polls[-1]["message"])


def drawn() -> None:
    """The library's flat wing rib drawn, read and drawn again at another size of its lightening holes, as the page asks each."""
    design = json.loads(Path("library/designs/flat-wing-rib.json").read_text(encoding="utf-8"))
    status, _, answer = asked("POST", "/v1/part-drawings", {"description": design["recipe"]})
    assert status == 200 and answer["state"] == "drawn" and answer["features"], answer
    _, _, read = asked("POST", "/v1/part-maps", {"file_base64": answer["file_base64"]})
    assert read["state"] == "read", read
    read["run_id"] = None
    setup = {"schema": "anisotropy.part-setup.v1", "regions": [], "supports": [], "loads": []}
    status, _, again = asked("POST", "/v1/part-redrawings", {"description": design["recipe"], "sizes": {"hole_d_mm": 25}, "design": design["id"],
                                                             "part_map": read["map"], "setup": setup})
    assert status == 200 and again["state"] == "drawn", again
    drawing = {key: answer[key] for key in ("state", "description", "map", "features")}
    redrawn = {key: again[key] for key in ("state", "description", "setup", "not_found", "design", "map", "features")}
    written("flat-wing-rib-drawn", "Answers of the API for the part page's browser test of a hole picked and changed (ADR-0172 amendment 13), "
            "from the design library's flat wing rib: drawn (its file left out), read, and drawn again with its lightening holes 25 mm "
            "across; written by scripts/make-part-page-fixtures.py --drawn from a running API", {"drawn": drawing, "read": read, "redrawn": redrawn})
    print({h["id"]: h.get("diameter_mm") for h in read["map"]["walls"][0]["holes"]}, len(read["drawing"]["holes"]), len(read["drawing"]["corners"]),
          sorted(answer["features"]), {h["id"]: h.get("diameter_mm") for h in again["map"]["walls"][0]["holes"]})


def damage(folder: Path) -> None:
    """The skin panel damaged and patched as the plan's approval left it, and a plate in inches: each run as the page polls it."""
    name = "skin-panel-surface"
    step = base64.b64encode((folder / f"{name}.step").read_bytes()).decode()
    _, _, read = asked("POST", "/v1/part-maps", {"file_base64": step})
    read["run_id"] = None
    approved = json.loads((PLANNER / "part-approve-damage.json").read_text(encoding="utf-8"))
    run = next(s["damage"] for s in approved["plan"]["steps"] if "damage" in s)
    polls = polled({"file_base64": step, "part_map": read["map"], "setup": approved["setup"], **run}, "/v1/part-damages")
    assert polls[-1]["state"] == "done", polls[-1]
    fields = {}  # the undamaged state's is drawn as the damaged one's is: left out, to keep the file small
    for state in ("damaged", "repaired"):
        status, _, fields[state] = asked("GET", f"/v1/part-damages/{polls[-1]['job_id']}/field?state={state}")
        assert status == 200, fields[state]
    about = ("Answers of the API for the page's tests of a damaged part (ADR-0237), from the fea test library's public part "
             f"{name}; written by scripts/make-part-page-fixtures.py --damage from a running API")
    with open(OUT / "part-damage.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump({"about": about, "read": read, "setup": approved["setup"], "asked": run, "polls": polls, "fields": fields}, f,
                  ensure_ascii=False, separators=(",", ":"))
        f.write("\n")

    step = base64.b64encode((folder / "plate-surface.step").read_bytes()).decode()
    _, _, plate = asked("POST", "/v1/part-maps", {"file_base64": step})
    wall = plate["map"]["walls"][0]
    x = [e["centre_mm"][0] for e in wall["edges"]]
    y = [e["centre_mm"][1] for e in wall["edges"]]
    edge = {"left": wall["edges"][x.index(min(x))]["id"], "right": wall["edges"][x.index(max(x))]["id"],
            "low": wall["edges"][y.index(min(y))]["id"], "high": wall["edges"][y.index(max(y))]["id"]}
    angles = (45, -45, 0, 90, 45, -45, 0, 90, 90, 0, -45, 45, 90, 0, -45, 45)
    setup = {"schema": "anisotropy.part-setup.v1",
             "regions": [{"id": "R1", "walls": [wall["id"]], "zero_degrees": [1, 0, 0],
                          "plies": [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": 0.18288} for a in angles]}],
             "supports": [{"id": "S1", "on": [{"wall": wall["id"], "edge": edge["left"]}], "holds": "clamped"},
                          {"id": "S2", "on": [{"wall": wall["id"], "edge": edge[k]} for k in ("low", "high")], "holds": "simply supported, free in plane"}],
             "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": wall["id"], "edge": edge["right"]}], "force_N": [4.4482216152605, 0, 0]}]}
    middle = [(min(x) + max(x)) / 2, (min(y) + max(y)) / 2, 0]
    run = {"damage": {"wall": wall["id"], "at_mm": middle, "diameter_mm": 50.8, "depth": "through"}, "repaired": True}
    inches = polled({"file_base64": step, "part_map": plate["map"], "setup": setup, **run}, "/v1/part-damages")
    assert inches[-1]["state"] == "done", inches[-1]
    written("part-damage-inches", "The API's answer on a damaged plate asked for in inches (ADR-0237), 24 by 16 in with a 2 in hole of damage in "
            "its middle; written by scripts/make-part-page-fixtures.py --damage from a running API",
            {"map": plate["map"], "setup": setup, "asked": run, "done": inches[-1]})
    for done in (polls[-1], inches[-1]):
        answer = done["result"]
        print([(s["is"], round(s["carries"]["factor"], 1), s["of_undamaged"], s["elements"]) for s in answer["states"]],
              {k: answer.get("patch", {}).get(k) for k in ("steps", "plies_per_step", "step_length_mm", "across_mm")}, answer.get("no_patch"))
    print([(p["state"], p.get("stage")) for p in polls], sorted(fields["repaired"]), Path(OUT / "part-damage.json").stat().st_size)


def polled(started_with: dict, route: str = "/v1/part-repairs") -> list[dict]:
    """A job started and polled until it ends: each state and stage once, and the end; the run ids taken out. Polled often, since the
    check, the site and the hand working each take a second or two."""
    status, headers, started = asked("POST", route, started_with)
    assert status == 202, started
    polls, seen = [started], {(started["state"], started.get("stage"))}
    while polls[-1]["state"] in ("queued", "running"):
        time.sleep(0.1)
        _, _, now = asked("GET", headers["location"])
        if (now["state"], now.get("stage")) not in seen or now["state"] not in ("queued", "running"):
            seen.add((now["state"], now.get("stage")))
            polls.append(now)
    for poll in polls:
        poll["run_id"] = None
    return polls


def written(name: str, about: str, body: dict) -> None:
    with open(OUT / f"{name}.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump({"about": about, **body}, f, ensure_ascii=False, indent=1)
        f.write("\n")


def repairs(folder: Path) -> None:
    """The wing's repair as the page starts it after its plan's approval, at the plan's pressure and at 8 kPa."""
    step = base64.b64encode((folder / "product-wing.step").read_bytes()).decode()
    _, _, read = asked("POST", "/v1/part-maps", {"file_base64": step})
    approved = json.loads((PLANNER / "part-approve-repair-wing.json").read_text(encoding="utf-8"))
    repair = next(s["repair"] for s in approved["plan"]["steps"] if s.get("repair"))
    setup = approved["setup"]
    eight = {**setup, "loads": [{**load, "pressure_kPa": 8.0} for load in setup["loads"]]}
    where = ("Written by scripts/make-part-page-fixtures.py --repairs from a running API on the fea library's public product wing "
             "(fea/tests/part_library.py), set up and repaired as tests/fixtures/planner/part-approve-repair-wing.json approves it")
    polls = polled({"file_base64": step, "part_map": read["map"], "setup": setup, "repair": repair})
    written("part-repair-wing-running", f"A part's repair as GET /v1/part-repairs/{{id}} answers it from its start to its end. {where}.",
            {"polls": polls})
    done = polls[-1]
    written("part-repair-wing-done", f"A part's repair as GET /v1/part-repairs/{{id}} answers it once done. {where}.", done)
    past = polled({"file_base64": step, "part_map": read["map"], "setup": eight, "repair": repair})[-1]
    written("part-repair-wing-past", f"A part's repair as GET /v1/part-repairs/{{id}} answers it once done, the pressure 8 kPa in place of "
            f"the plan's 0.5 kPa, so the adhesive is past its elastic limit. {where}.", past)
    status, _, analyzed = asked("POST", "/v1/repairs/analyze", {"repair": done["result"]["repair_file"]})
    assert status == 200, analyzed
    analyzed["run_id"] = None
    written("part-repair-wing-analyze", "The repair page's hand calculation of the repair the part page opens there "
            "(part-repair-wing-done.json, its repair_file), as POST /v1/repairs/analyze answers it. Written by "
            "scripts/make-part-page-fixtures.py --repairs from a running API.", analyzed)
    for name, poll in (("done", done), ("past", past)):
        result = poll.get("result") or {}
        print(name, poll["state"], poll.get("problem"), result.get("says"))


REFERENCE_QUESTIONS = ("what does a strength ratio of 1.5 mean", "why are plus and minus 45 plies on the outside",
                       "is the joint between the spar and the skin modelled", "does the check include buckling",
                       "how are the support reactions worked out from the element forces", "why is the sky blue?",
                       "why is the strength less certain at a clamped edge?", "why is the lowest strength ratio at the root not known from this model?")


def references() -> None:
    """The sections the part's chat is handed for each question, as `partReferences` in lib/studio-api.ts asks for them."""
    answers = {}
    for question in REFERENCE_QUESTIONS:
        status, _, found = asked("POST", "/v1/workspace/theory-sections", {"question": question, "about": "part", "limit": 3})
        assert status == 200, found
        answers[question] = {**found, "run_id": None}
    written("part-references", "What POST /v1/workspace/theory-sections answers the part's chat for a question of rules or theory "
            "(about \"part\", limit 3), by question. Written by scripts/make-part-page-fixtures.py --references from a running API; write "
            "it again when the pages change.", {"answers": answers})
    for question, found in answers.items():
        print(question, [s["id"] for s in found["sections"]])


if __name__ == "__main__":
    if "--api" in sys.argv:
        API = sys.argv[sys.argv.index("--api") + 1]
    if "--references" in sys.argv[1:]:
        references()
    elif "--drawn" in sys.argv[1:]:
        drawn()
    elif "--study" in sys.argv[1:]:
        study()
    elif "--damage" in sys.argv[2:]:
        damage(Path(sys.argv[1]))
    elif "--field" in sys.argv[2:]:
        field(Path(sys.argv[1]))
    elif "--repairs" in sys.argv[2:]:
        repairs(Path(sys.argv[1]))
    else:
        main(Path(sys.argv[1]))
