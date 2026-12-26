"""A confirmed reading made into a plate's setup and the plan that runs it (ADR-0233), by code alone: no model is asked, nothing is
guessed, and what the plate's page cannot take is said before anything is solved.

The statement's x is the page's x, across the width, and its y the page's y, along the length, so a place and a stress keep their axis.
The page counts a ply's angle from y (ADR-0065), so an angle the statement counts from x is turned here. An edge's four answers become
the directions it holds: its deflection z, its movement across and along itself, and its tilts. Where nothing holds the plate in its
plane, two corners are held just enough that it cannot drift, which puts no force in it.

`built` gives the content a project keeps, what must be answered first (`needs`), what the page cannot take (`cannot`), what is asked
and not answered here (`left`), and the plan's answers, each with the place and the quantity to read when the statement names them, so
the page reads them with no model (`fea` places, ADR-0181).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from . import draft, planner, setup_tools
from .plate_proposals import EDGE_NORMAL
from .proposals import turned_from_x
from .pull_words import speaks_of_breaking
from .statement_words import bare, number, unit

SYSTEMS = {"mm-MPa": {"length": Decimal("0.001"), "stress": Decimal(10) ** 6, "force": Decimal(1)},
           "in-psi": {"length": Decimal("0.0254"), "stress": Decimal("6894.757293168361"), "force": Decimal("4.4482216152605")}}
SIDES = {"x_low": ("Edge-Left",), "x_high": ("Edge-Right",), "y_low": ("Edge-Bottom",), "y_high": ("Edge-Top",), "hole_edge": ("Hole",),
         "all_edges": ("Edge-Left", "Edge-Right", "Edge-Bottom", "Edge-Top")}
ACROSS = {"x": ("Edge-Left", "Edge-Right"), "y": ("Edge-Bottom", "Edge-Top")}  # the two edges a load along x, or y, pulls on
TILT = {1: 5, 2: 4}  # the tilt that is a movement along x, or y, growing through the thickness
OWN = {"E1": "own_E1", "E2": "own_E2", "G12": "own_G12", "nu12": "own_nu12", "G13": "G13", "G23": "G23"}
STRENGTHS = {"Xt": "own_F1t", "Xc": "own_F1c", "Yt": "own_F2t", "Yc": "own_F2c", "S": "own_F6"}
CRITERIA = {"max_stress": "maximum stress", "tsai_hill": "Tsai-Hill", "tsai_wu": "Tsai-Wu"}  # what the plate's page works
STRESSES = {"x": ("sigma_x", "σx"), "y": ("sigma_y", "σy"), "xy": ("tau_xy", "τxy"), "xz": ("tau_xz", "τxz"), "yz": ("tau_yz", "τyz"),
            "11": ("S11", "σ1"), "22": ("S22", "σ2"), "12": ("S12", "τ12"), "13": ("S13", "τ13"), "23": ("S23", "τ23")}
STRAINS = {"11": ("E11", "ε1"), "22": ("E22", "ε2"), "12": ("E12", "γ12")}
NOT_HERE = {"buckling_load": "the buckling load", "mode_shape": "the mode shape", "frequency": "the natural frequency", "curvature": "the curvature",
            "stiffness": "the stiffness matrices", "laminate_constants": "the laminate's constants", "thermal_expansion": "the thermal expansion",
            "thermal_resultants": "the thermal loads", "load_to_apply": "the load to apply"}
MOST_ANSWERS = 12
CORNER = Decimal("0.0001")  # of a side: a box so small holds the corner's own node and no other, on any mesh
SHARE = re.compile(r"([+-]?)\s*(\d*\.?\d*)\s*\*?\s*[a-z]\s*(?:/\s*(\d+))?", re.I)
_MIDDLE = re.compile(r"(?:(?:at|in|of)\s+)?(?:the\s+)?(?:plate's\s+)?(?:cent(?:er|re)|middle)(?:\s+point)?(?:\s+of\s+the\s+(?:plate|panel|laminate|sheet))?", re.I)
WAITS = frozenset({"several", "which_edge", "support_unclear", "load_to_find", "count_differs", "not_found"})  # in doubt with no click that settles it


@dataclass
class Built:
    content: dict[str, Any] | None = None
    needs: list[dict[str, str]] = field(default_factory=list)  # what must be answered before anything is solved: {field, words}
    cannot: list[str] = field(default_factory=list)  # what the statement says and the plate's page does not take
    left: list[str] = field(default_factory=list)  # what is asked and not answered here
    answers: list[dict[str, Any]] = field(default_factory=list)  # {question, quote, read: {place, quantity} or None}

    @property
    def ready(self) -> bool:
        return not self.needs and not self.cannot


def needs_of(reading: dict[str, Any]) -> list[dict[str, str]]:
    """What the reading leaves open that the setup cannot do without, in the reading's own words. A place or a question left out never
    stops the run: the largest value is given instead."""
    return [{"field": name, "words": flag["words"]} for name, shown in reading["fields"].items() if name not in ("places", "asks") for flag in shown["flags"]
            if flag["state"] == "missing" or (flag["state"] == "check" and ("choice" in flag or flag["code"] in WAITS))]


def _digits(value: Decimal) -> str:
    return setup_tools._js_written(value)


class _Builder:
    def __init__(self, reading: dict[str, Any]):
        self.reading, self.setup = reading, reading["setup"]
        self.out = Built(needs=needs_of(reading))
        size = self.setup.get("x") or {}
        words = str(size.get("text", "")).partition(" ")[2]
        known = unit(words) if words else None
        self.system = "in-psi" if (known.system if known is not None else self.setup.get("system")) == "US" else "mm-MPa"
        self.held: dict[str, set[int]] = {}
        self.changes: list[dict[str, Any]] = []
        self.said: dict[str, str] = {}  # an own material's name and source, which no change sets

    def to(self, si: str | Decimal, kind: str) -> Decimal:
        return Decimal(si) / SYSTEMS[self.system][kind]

    def need(self, name: str, words: str) -> None:
        self.out.needs.append({"field": name, "words": words})

    def row(self, key: str, value: str) -> None:
        self.changes.append({"action": "row", "key": key, "value": value})

    # ---- the plate

    def size(self) -> None:
        if any(self.setup[axis]["si"] is None for axis in ("x", "y")):
            self.need("size", "I cannot tell the size of both sides from the words. What are they?")
            return
        self.x, self.y = (Decimal(self.setup[axis]["si"]) for axis in ("x", "y"))
        self.row("width", _digits(self.to(self.x, "length")))
        self.row("length", _digits(self.to(self.y, "length")))
        hole = self.setup.get("hole") or []
        across = [Decimal(h["si"]) * (2 if h["what"] == "radius" else 1) for h in hole if h["what"] in ("diameter", "radius") and h["si"]]
        if hole and not across:
            self.out.cannot.append("The plate's page takes one round hole at the middle, and this one is not given by its diameter.")
        elif len(set(across)) > 1:
            self.out.cannot.append("The plate's page takes one hole, and the statement gives several.")
        elif across:
            self.row("hole_diameter", _digits(self.to(across[0], "length")))
        holes = self.setup.get("holes") or {"count": 1, "at": []}
        if holes["count"] > 1:
            self.out.cannot.append(f"The plate's page takes one hole, and the statement has {holes['count']}.")
        elif any("other" in (at["x"], at["y"]) or [self._along(at, "x"), self._along(at, "y")] != [self.x / 2, self.y / 2] for at in holes["at"]):
            self.out.cannot.append("The plate's page takes a hole in the plate's own middle, and this one is somewhere else.")

    def plies(self) -> None:
        layup = self.setup["layup"]
        angles = [Decimal(a) * (-1 if self.setup.get("positive") == "clockwise" else 1) for a in layup["plies"]]
        page = [turned_from_x(a) if self.setup.get("zero", "x") == "x" else a for a in angles]
        self.changes.append({"action": "layup", "value": f"[{'/'.join(setup_tools._angle_text(float(a)) for a in page)}]"})
        self.page_plies = page
        thick = self._thick(layup, angles)
        if thick is None:
            return
        self.thick = thick
        keys = len(setup_tools._ply_keys())
        if len(page) > keys and page == page[::-1] and thick == thick[::-1] and len(page) % 2 == 0:
            thick = thick[: len(thick) // 2]  # the rows hold the half that is mirrored
        elif len(page) > keys:
            self.out.cannot.append(f"The plate's page takes {keys} plies, or twice that when they mirror each other, and this has {len(page)}.")
        texts = [_digits(self.to(t, "length")) for t in thick]
        self.row("ply_thickness", texts[0] if len(set(texts)) == 1 else ", ".join(texts))

    def _thick(self, layup: dict[str, Any], angles: list[Decimal]) -> list[Decimal] | None:
        """Each ply's thickness, bottom first: as listed, one for every ply, one for each angle, or an equal share of the plate's."""
        count, whole = len(angles), self.setup.get("thickness")
        shared = [Decimal(whole["si"]) / count] * count if whole else None
        if shared and self.reading.get("choices", {}).get("thickness") == "stated":
            return shared
        if len(self.setup.get("ply_thicknesses", [])) == count:
            return [Decimal(t) for t in self.setup["ply_thicknesses"]]
        single = [p for p in self.setup.get("ply_thickness", []) if p["si"]]
        if len({p["si"] for p in single}) == 1:
            return [Decimal(single[0]["si"])] * count
        if single:
            stated = [Decimal(a) for a in layup["plies"]]
            by = [{Decimal(p["si"]) for p in single if a in {Decimal(n) for n in re.findall(r"[+-]?\d+(?:\.\d+)?", p["only_for"].replace("−", "-"))}} for a in stated]
            if all(len(b) == 1 for b in by):
                return [b.pop() for b in by]
            self.need("size", "The statement gives several ply thicknesses. Which ply has which?")
            return None
        if shared:
            return shared
        self.need("size", "How thick is one ply?")
        return None

    def material(self) -> None:
        kept = [m for m in self.setup["material"] if m["of"] == "ply" and (m["library"] or m["sizes"])]
        if len(kept) != 1:
            self.need("material", "Which material are the plies of?" if not kept else "The statement names several materials. Which one are the plies of?")
            return
        held = kept[0]
        if held["library"]:
            self.row("library", held["library"])
            self._interaction()
            return
        self.said = {"own_name": re.sub(r"[^A-Za-z0-9_-]+", "-", held["name"]).strip("-")[:40] or "as-stated", "own_source": "the problem's own statement"}
        sizes = held["sizes"]
        for role, key in OWN.items():
            got = sizes.get(role)
            if got is None or got["si"] is None:
                self.need("material", f"What is {role}, with its unit?")
                continue
            self.row(key, _digits(Decimal(got["si"]) if role == "nu12" else self.to(got["si"], "stress")))
        strengths = {key: sizes[role]["si"] for role, key in STRENGTHS.items() if sizes.get(role) and sizes[role]["si"]}
        if len(strengths) == len(STRENGTHS):
            for key, si in strengths.items():
                self.row(key, _digits(abs(self.to(si, "stress"))))
            self._interaction()

    def _interaction(self) -> None:
        if self.setup.get("f12"):
            self.row("f12_star", _digits(Decimal(self.setup["f12"])))

    # ---- the edges

    def edges(self, where: str) -> tuple[str, ...]:
        if where in SIDES:
            return SIDES[where]
        if where in ("long_edges", "short_edges"):
            if self.x == self.y:
                self.need("supports", "The two sides are equal, so I cannot tell the long edges from the short ones. Which edges are they?")
                return ()
            along_x = (self.x > self.y) == (where == "long_edges")  # these edges run along x
            return ACROSS["y"] if along_x else ACROSS["x"]
        loaded = {load["component"] for load in self.setup["loads"] if load["component"] in ("x", "y") and load["on"] == "edges"}
        if where in ("loaded_edges", "unloaded_edges"):
            if len(loaded) != 1:
                self.need("supports", "I cannot tell which edges are the loaded ones. Are they the edges at the ends of x, or of y?")
                return ()
            axis = loaded.pop()
            return ACROSS[axis if where == "loaded_edges" else ("y" if axis == "x" else "x")]
        return ()

    def holds(self) -> None:
        for support in self.setup["supports"]:
            if support["where"] == "point":
                continue  # it only stops a drift, as the corners below do
            for region in self.edges(support["where"]):
                across = EDGE_NORMAL[region][0] if region in EDGE_NORMAL else 1
                along = 3 - across
                dofs = {3} if support["deflection"] == "held" else set()
                if support["normal"] == "held":
                    dofs.add(across)
                if support["along"] == "held":
                    dofs.add(along)
                if support["rotation"] == "held":
                    dofs |= {4, 5}
                elif support["along"] == "held" and support.get("through", "not_said") != "no":
                    dofs.add(TILT[along])  # the edge does not slide along itself at any height
                self.held[region] = self.held.get(region, set()) | dofs

    def drift(self) -> None:
        """Corners held only as far as the edges leave the plate free to drift, so that they carry no force: its movement in its plane, and,
        with no load across it, out of its plane. With a load across it, a plate its edges leave free is not one to solve."""
        x, y = float(self.x), float(self.y)
        ends = {"Edge-Left": ((0, 0), (0, y)), "Edge-Right": ((x, 0), (x, y)), "Edge-Bottom": ((0, 0), (x, 0)), "Edge-Top": ((0, y), (x, y))}
        rows = [_drift_row(d, at, x + y) for region, dofs in self.held.items() for d in sorted(dofs)
                for at in ends.get(region, ((x / 2, 0), (x / 2, y), (0, y / 2)))]
        if _rank([r for r in rows if any(r[3:])]) < 3 and any(p["action"] == "pressure" or p.get("dof") == 3 for p in self.pushes):
            self.need("supports", "As I read the supports, the plate would tip or fall away under this load. How are its edges held?")
            return
        boxes, held = [], []
        w, h = self.to(self.x, "length") * CORNER, self.to(self.y, "length") * CORNER
        for name, at in (("Corner-A", (0, 0)), ("Corner-B", (x, 0)), ("Corner-C", (0, y))):
            dofs = []
            for d in (1, 2, 3):
                row = _drift_row(d, at, x + y)
                if _rank([*rows, row]) > _rank(rows):
                    rows.append(row)
                    dofs.append(d)
            if dofs:
                far, top = (self.to(side, "length") if at[k] else Decimal(0) for k, side in enumerate((self.x, self.y)))
                boxes.append({"name": name, "x0": _digits(far - w if at[0] else far), "x1": _digits(far if at[0] else w),
                              "y0": _digits(top - h if at[1] else top), "y1": _digits(top if at[1] else h)})
                held.append({"action": "hold", "region": name, "dofs": dofs})
        self.boxes, self.pins = boxes, held

    # ---- the loads

    def loads(self) -> None:
        self.pushes: list[dict[str, Any]] = []
        thickness = sum(self.thick, Decimal(0))
        for load in self.setup["loads"]:
            kind, component = load["quantity"], load["component"]
            name = "load of this kind" if kind == "other" else kind.replace("_", " ")
            if load["si"] is None or load["to"]:
                self.need("loads", f"The {name} has no single size I can set up. How large is it, with its unit?")
                continue
            size = Decimal(load["si"])
            if kind == "pressure" and load["on"] in ("face", "body"):
                if load["shape"] == "other":
                    self.out.cannot.append("The plate's page takes a pressure that is even or a half sine wave both ways, and this one is neither.")
                    continue
                value = -abs(size) if load["sense"] == "up" else abs(size) if load["sense"] == "down" else size
                self.pushes.append({"action": "pressure", "region": "Face", "value": _digits(self.to(value, "stress")),
                                    **({"distribution": "sine"} if load["shape"] == "sine" else {})})
            elif load["on"] == "edges" and kind in ("force_per_length", "stress", "force") and component in ("x", "y"):
                total = {"force_per_length": size, "stress": size * thickness, "force": size}[kind] * (1 if kind == "force" else self.y if component == "x" else self.x)
                self._pull(component, -abs(total) if load["sense"] == "compression" else abs(total) if load["sense"] == "tension" else total)
            elif load["on"] == "edges" and kind in ("force_per_length", "stress") and component == "xy":
                self._shear(size if kind == "force_per_length" else size * thickness)
            elif load["on"] == "edges" and kind == "displacement" and component in ("x", "y"):
                low, high = ACROSS[component]
                dof, out = EDGE_NORMAL[high]
                self.held.setdefault(low, set()).add(dof)
                self.held.get(high, set()).discard(dof)
                sign = -1 if load["sense"] == "compression" else 1
                self.pushes.append({"action": "move", "region": high, "dof": dof, "value": _digits(self.to(abs(size), "length") * sign * out)})
            elif load["on"] == "edges" and component == "z" and kind in ("force_per_length", "stress", "force") and load.get("edge") in ("x_low", "x_high", "y_low", "y_high"):
                (region,) = SIDES[load["edge"]]
                total = {"force_per_length": size, "stress": size * thickness, "force": size}[kind] * (1 if kind == "force" else self.y if load["edge"][0] == "x" else self.x)
                total = abs(total) if load["sense"] == "up" else -abs(total) if load["sense"] == "down" else -total  # pressed down when not said, as a pressure is
                self.pushes.append({"action": "force", "region": region, "dof": 3, "value": _digits(self.to(total, "force"))})
            elif load["on"] == "edges" and component in ("not_said", "z") and kind in ("force_per_length", "stress", "force"):
                self.need("loads", f"Which way does the {name} act, along x or along y?")
            else:
                where = {"patch": " on a part of the face", "point": " at a point"}.get(load["on"], "")
                self.out.cannot.append(f"The plate's page does not take a {name}{where} yet.")
        self.pushes = [push for n, push in enumerate(self.pushes) if push not in self.pushes[:n]]  # one load read twice is one
        acting = [(push["action"], push["region"], push.get("dof")) for push in self.pushes]
        if len(set(acting)) < len(acting):  # the page keeps one of each, so the other would be lost
            self.out.cannot.append("The statement gives more than one load in the same direction on the same place, and the plate's page takes one. If they act together, add their sum in words.")

    def _pull(self, component: str, total: Decimal) -> None:
        """A load along x or y on the two edges it pulls: on both, equal and opposite, or on the free one where a support holds the other."""
        free = [region for region in ACROSS[component] if EDGE_NORMAL[region][0] not in self.held.get(region, set())]
        if not free:
            self.out.cannot.append(f"Both edges the load along {component} acts on are held against it, so it would go into the supports.")
        for region in free:
            dof, out = EDGE_NORMAL[region]
            self.pushes.append({"action": "force", "region": region, "dof": dof, "value": _digits(self.to(total * out, "force"))})

    def _shear(self, per: Decimal) -> None:
        for region, (across, out) in EDGE_NORMAL.items():
            along = 3 - across
            if along in self.held.get(region, set()):
                self.out.cannot.append("An edge that carries the shear is held along itself, so the shear would go into the support.")
                return
            side = self.y if across == 1 else self.x
            self.pushes.append({"action": "force", "region": region, "dof": along, "value": _digits(self.to(per * side * out, "force"))})

    # ---- what is asked

    def asks(self) -> None:
        for ask in self.setup["asks"] or [{"component": "not_said", "place": "", **m} for m in self.setup.get("measured", []) if m["quantity"] != "other"]:
            kind = ask["quantity"]
            if kind in NOT_HERE:
                self.out.left.append(NOT_HERE[kind])
            elif kind == "other":
                self.answer(ask["quote"].strip().rstrip(".?!") + "?", ask["quote"])
            elif kind in ("first_ply_failure", "failure_index", "failure_load"):
                self._failure(ask)
            elif kind == "reliability":  # one question the page knows, whatever the statement's words; a yes or no is answered as one
                self.answer("Can this result be trusted?" if ask.get("how") == "yes_no" else "How far can this result be trusted?", ask["quote"])
            elif kind == "reaction":
                self.answer("What is the reaction?", ask["quote"])
            else:
                self._value(ask)
        if not self.out.answers:  # nothing is asked, or nothing that this page answers
            self.answer("What is the largest deflection?", None)
            self.answer("Which ply fails first, and at what load?" if self._fails() else "What is the largest ply stress along the fibres?", None)

    def _failure(self, ask: dict[str, Any]) -> None:
        """The first ply to fail, by the criterion the statement names and beside the factor of safety it wants; one the page does not
        work is said, never answered by another."""
        named, safety = ask.get("criterion", "not_said"), ask.get("safety", "").strip()
        if named == "other":
            self.out.left.append(f"the first ply to fail by {ask['method'].strip() or 'the criterion named'}")
            return
        by = f" by {CRITERIA[named]}" if named in CRITERIA else ""
        self.answer(f"Which ply fails first{by}, and at how many times the load? A factor of safety of {safety} is wanted." if safety
                    else f"Which ply fails first{by}, and at what load?", ask["quote"])

    def _fails(self) -> bool:
        return any(m["library"] or set(STRENGTHS) <= set(m["sizes"]) for m in self.setup["material"])

    def answer(self, question: str, quote: str | None, read: dict[str, Any] | None = None) -> None:
        entry = {"question": question[: planner.MAX_QUESTION], "quote": quote, "read": read}
        if len(self.out.answers) < MOST_ANSWERS and not any(a["question"] == entry["question"] for a in self.out.answers):
            self.out.answers.append(entry)

    def _value(self, ask: dict[str, Any]) -> None:
        kind = ask["quantity"]
        if kind == "deflection":
            wanted = [("U3", "the deflection")]
        else:
            table = STRAINS if "strain" in kind else STRESSES
            every = ("11", "22", "12") if kind in ("ply_stress", "ply_strain", "strain") else ("x", "y", "xy")
            wanted = [table[c] for c in ([ask["component"]] if ask["component"] in table else every)]
        for quantity, name in wanted:
            read: list[tuple[str, dict[str, Any]]] = []
            for made in (self._read(place, quantity) for place in self._named(ask["place"], quantity)):
                if made is not None and all(made[1] != kept for _, kept in read):  # one place under two names is read once
                    read.append(made)
            for words, place in read:
                self.answer(f"What is {name} {words}?", ask["quote"], {"place": place, "quantity": quantity})
            if not read:
                words = ask["place"].strip()
                self.answer(f"What is {name} {words}?" if words else f"What is the largest {name.removeprefix('the ')}?", ask["quote"])

    def _named(self, words: str, quantity: str) -> list[dict[str, Any]]:
        """The places an ask's own words name: the one with those words, else each whose words are among them, or that they are among. The
        plain middle is the plate's own middle, never the middle of an edge; a stress there is read at each height a place gives it."""
        asked = bare(words)
        if not asked:
            return []
        known = [p for p in self.setup["places"] if p["known"] == "words"]
        found = [p for p in known if bare(p["quote"]) == asked]
        if not found and _MIDDLE.fullmatch(words.strip()):
            middle = [self.x / 2, self.y / 2]
            found = [p for p in known if _MIDDLE.fullmatch(p["quote"].strip())]
            if not found and quantity != "U3":
                found = [p for p in known if [self._along(p, axis) for axis in ("x", "y")] == middle]
        else:
            found = found or [p for p in known if _among(bare(p["quote"]), asked)] or [p for p in known if _among(asked, bare(p["quote"]))]
        if not found and re.search(r"\b(?:cent(?:er|re)|middle)\b", words, re.I):
            found = [{"quote": words, "x": "center", "y": "center", "z": "", "unit": "", "ply": "", "face": "not_said", "known": "words"}]
        return found

    def _read(self, place: dict[str, Any], quantity: str) -> tuple[str, dict[str, Any]] | None:
        """A place as the fea package reads it, in the model's own unit and from its corner, and the statement's words for it."""
        at = [self._along(place, axis) for axis in ("x", "y")]
        if at == [None, None]:
            return None
        words = place["quote"].strip()
        if not re.match(r"(?:at|in|on|along)\b", words, re.I):
            words = f"at {words}"
        sides = (self.x, self.y)
        for k in (0, 1):
            if at[k] is None:
                at[k] = sides[k] / 2
                words += f", halfway along {'xy'[k]}"
        if any(not 0 <= v <= side for v, side in zip(at, sides, strict=True)):
            self.need("places", f"{place['quote']} is outside the plate as I read it. Where are x and y measured from?")
            return None
        point: Any = "centre" if at == [side / 2 for side in sides] and "hole" not in self.setup else [float(self.to(v, "length")) for v in at]
        spec: dict[str, Any] = {"point": point}
        if quantity != "U3":
            through = self._height(place)
            if through is None:
                return None
            spec["through"] = through
        return words, spec

    def _along(self, place: dict[str, Any], axis: str) -> Decimal | None:
        text, side = place[axis].strip().lower(), self.x if axis == "x" else self.y
        if not text:
            return None
        if text in ("low", "high", "center"):
            return {"low": Decimal(0), "high": side, "center": side / 2}[text]
        start = side / 2 if self.setup["origin"]["along"] == "center" else Decimal(0)
        share = _share(text)
        value = share * side if share is not None else self._length(text, place["unit"])
        return None if value is None else start + value

    def _length(self, text: str, unit_said: str) -> Decimal | None:
        value, known = number(text), unit(unit_said) if unit_said.strip() else None
        if value is None or (known is not None and known.measures != "length"):
            return None
        return value * (known.si if known is not None else SYSTEMS[self.system]["length"])

    def _height(self, place: dict[str, Any]) -> dict[str, Any] | None:
        ply, text = number(place["ply"]) if place["ply"].strip() else None, place["z"].strip().lower()
        if ply is not None:
            count = len(self.page_plies)
            n = int(ply) if (place.get("ply_from") or self.setup["layup"]["first"]) == "bottom" else count + 1 - int(ply)
            if not 1 <= n <= count:
                self.need("places", f"{place['quote']} names ply {place['ply']}, and the laminate has {count}. Which ply is it?")
                return None
            low = sum(self.thick[: n - 1], Decimal(0)) - sum(self.thick, Decimal(0)) / 2
            face = {"low": "bottom", "high": "top", "center": "middle"}.get(text, "") if place["face"] == "not_said" else place["face"]
            if face == "middle":
                return {"ply": n, "z": float(self.to(low + self.thick[n - 1] / 2, "length"))}
            z = self._z(text, place["unit"]) if text and not face else None
            if z is None:
                return {"ply": n, **({"face": face} if face in ("top", "bottom") else {})}
            slack = self.thick[n - 1] / 100  # a height printed to a few figures
            if not low - slack <= z <= low + self.thick[n - 1] + slack:
                self.need("places", f"{place['quote']}: that height is not in ply {place['ply']} as I count the plies. Which is meant?")
                return None
            for edge, side in ((low, "bottom"), (low + self.thick[n - 1], "top")):
                if abs(z - edge) <= slack:
                    return {"ply": n, "face": side}
            return {"ply": n, "z": float(self.to(z, "length"))}
        if place["face"] in ("top", "bottom"):
            return {"z": place["face"]}
        if text in ("low", "high", "center") or place["face"] == "middle":
            return {"z": {"low": "bottom", "high": "top"}.get(text, "mid")}
        z = self._z(text, place["unit"]) if text else None
        return None if z is None else {"z": float(self.to(z, "length"))}

    def _z(self, text: str, unit_said: str) -> Decimal | None:
        """A height as written, a length or a share of the thickness, measured up from mid-thickness."""
        whole = sum(self.thick, Decimal(0))
        share = _share(text)
        value = share * whole if share is not None else self._length(text, unit_said)
        if value is None:
            return None
        start = self.setup["origin"]["height"]
        return value if start == "middle" else value - whole / 2 if start == "bottom" else whole / 2 - abs(value)

    # ---- the drawing beside it

    def picture(self) -> dict[str, Any] | None:
        """The plate as the card draws it, on the statement's own axes: its two sides, how each edge is held, where 0° runs, each ply's
        angle and what loads it. What is not read yet is left out; None with no size."""
        x, y = self.setup.get("x"), self.setup.get("y")
        if not x or not y or self.setup.get("round"):
            return None
        self.x, self.y = Decimal(x["si"]), Decimal(y["si"])
        said = self.reading["fields"]["supports"]["state"] != "missing"
        edges = dict.fromkeys(("x_low", "x_high", "y_low", "y_high"), "free" if said else "open")
        asked = list(self.out.needs)
        for support in self.setup["supports"]:
            for region in self.edges(support["where"]):
                side = next((name for name, regions in SIDES.items() if regions == (region,)), "")
                if side in edges:
                    edges[side] = "clamped" if support["rotation"] == "held" and support["deflection"] == "held" else \
                        "supported" if support["deflection"] == "held" else "guided" if "held" in (support["normal"], support["along"]) else edges[side]
        self.out.needs = asked  # an edge that cannot be told is asked about by the setup, not by the drawing
        return {"x": x["text"], "y": y["text"], "ratio": round(float(self.x / self.y), 4), "edges": edges, "zero": self.setup.get("zero"),
                "plies": (self.setup.get("layup") or {}).get("plies", []), "clockwise": self.setup.get("positive") == "clockwise",
                "hole": bool(self.setup.get("hole")),
                "loads": [{k: load[k] for k in ("quantity", "component", "on", "sense", "shape")} for load in self.setup["loads"]]}

    # ---- all of it

    def build(self) -> Built:
        if self.reading["kind"] != "plate":
            self.out.cannot.append("This is a laminate with no edges, which the laminate's page takes.")
        if self.setup.get("round"):
            self.out.cannot.append("The plate's page takes rectangles, and this region is round.")
        if "sandwich" in self.setup:
            self.out.cannot.append("The plate's page takes plies of one material, and this is a sandwich with a core.")
        elif len(set((self.setup.get("layup") or {}).get("of", []))) > 1:
            self.out.cannot.append("The plate's page takes plies of one material, and these are of more than one.")
        if self.out.needs or self.out.cannot:
            return self.out
        self.size()
        if self.out.needs:
            return self.out
        self.plies()
        self.material()
        self.holds()
        if self.out.needs:
            return self.out
        self.loads()
        self.drift()
        self.asks()
        if self.out.ready:
            self._content()
        return self.out

    def _content(self) -> None:
        content = draft.blank_content(setup_tools.plate_test(), self.system)
        content["form"].update(self.said)
        content["plate"] = {"supports": [], "loads": [], "regions": self.boxes}
        holds = [{"action": "hold", "region": region, "dofs": sorted(dofs)} for region, dofs in self.held.items() if dofs]
        changes = [*self.changes, *holds, *self.pins, *self.pushes]
        for at in range(0, len(changes), setup_tools.MAX_CHANGES):
            made = setup_tools.change_setup(content, changes[at: at + setup_tools.MAX_CHANGES])
            if not made.ok:
                self.out.cannot.extend(f"{entry['reason'][:1].upper()}{entry['reason'][1:]}." for entry in made.refused)
                return
            content = made.content
        self.out.content = content


def _share(text: str) -> Decimal | None:
    """A place written as a share of its side or of the thickness: "a/2", "3b/4", "h", "-t/4"."""
    m = SHARE.fullmatch(text.replace("−", "-").strip())
    if m is None or (m.group(3) and int(m.group(3)) == 0):
        return None
    value = (Decimal(m.group(2)) if m.group(2) not in ("", ".") else Decimal(1)) / Decimal(m.group(3) or 1)
    return -value if m.group(1) == "-" else value


def _among(part: str, whole: str) -> bool:
    """Whether some words are among others, a number in them whole: "x=1" is not among "x=10", nor "ply1" among "ply12"."""
    return bool(part) and re.search(rf"(?<![\d.]){re.escape(part)}(?!\.?\d)" if part[0].isdigit() else rf"{re.escape(part)}(?!\.?\d)", whole) is not None


def _drift_row(dof: int, at: tuple[float, float], scale: float) -> list[float]:
    """What a hold at a point says of the plate's six drifts: along x and y and about z, then along z and about x and y."""
    x, y = at[0] / scale, at[1] / scale
    return {1: [1.0, 0.0, -y, 0.0, 0.0, 0.0], 2: [0.0, 1.0, x, 0.0, 0.0, 0.0], 3: [0.0, 0.0, 0.0, 1.0, y, -x],
            4: [0.0, 0.0, 0.0, 0.0, 1.0, 0.0], 5: [0.0, 0.0, 0.0, 0.0, 0.0, 1.0], 6: [0.0, 0.0, 1.0, 0.0, 0.0, 0.0]}[dof]


def _rank(rows: list[list[float]]) -> int:
    left, rank = [list(r) for r in rows], 0
    for column in range(6):
        pivot = max(left, key=lambda r: abs(r[column]), default=None)
        if pivot is None or abs(pivot[column]) < 1e-9:
            continue
        left.remove(pivot)
        left = [[a - b * r[column] / pivot[column] for a, b in zip(r, pivot, strict=True)] for r in left]
        rank += 1
    return rank


def built(reading: dict[str, Any], choices: dict[str, str] | None = None) -> Built:
    """The setup a reading comes to, and what stands in its way."""
    return _Builder({**reading, "choices": dict(choices or {}),
            "past_first_ply": reading["kind"] == "plate" and past_first_ply(reading["setup"])}).build()


def name_of(content: dict[str, Any]) -> str:
    """A name for the project: the plate's two sides with their unit."""
    form = setup_tools.form_of(content)
    return f"Plate {form['width']} × {form['length']} {setup_tools.unit_labels(form)['length']}"


def steps_of(made: Built) -> list[dict[str, Any]]:
    """The plan of a confirmed reading: the setup is the project's already, so it checks, runs, checks the result and answers."""
    steps = [planner._step(0, "check", planner.LINES["check"]), planner._step(0, "run", planner.LINES["run"]), planner._step(0, "qa", planner.QA_LINES[True])]
    for answer in made.answers:
        step = planner._step(0, "answer", planner.answer_line(answer["question"]), quote=answer["quote"], question=answer["question"])
        steps.append({**step, **({"read": answer["read"]} if answer["read"] else {})})
    return [{**step, "n": n} for n, step in enumerate(steps, start=1)]


MEASURED = (("length", "Lengths"), ("pressure", "pressure and stiffness"), ("force_per_length", "loads per width"), ("force", "forces"),
            ("temperature", "temperature"))


def _units_line(lines: list[dict[str, str]]) -> list[dict[str, str]]:
    """The units in one line, "Lengths in mm, pressure and stiffness in kPa and GPa": each value already stands with its own on its row."""
    found: dict[str, list[str]] = {}
    for line in lines:
        words = line["text"].rpartition(": ")[2].split()
        name = next((" ".join(words[k:]) for k in range(1, len(words)) if unit(" ".join(words[k:])) is not None), "")
        if name and name not in found.setdefault(unit(name).measures, []):
            found[unit(name).measures].append(name)
    said = [f"{words} in {' and '.join(found[measures])}" for measures, words in MEASURED if measures in found]
    return [{"text": ", ".join(said)[:1].upper() + ", ".join(said)[1:], "quote": ""}] if said else lines


def past_first_ply(setup: dict[str, Any]) -> bool:
    """Whether a reading is of a strip whose end is moved in its plane and whose failure load, or anything else of its breaking, is asked: what a part followed to failure
    answers and the plate's page, which stops at the first ply failure, does not (ADR-0206 amendment 40). It is read from the fields, so it
    holds whatever words the statement uses."""
    loads = setup.get("loads") or []
    return bool(loads) and all(load["quantity"] == "displacement" and load["on"] == "edges" and load["component"] != "z"
                               and load["sense"] not in ("up", "down") for load in loads) \
        and any(ask["quantity"] == "failure_load" or speaks_of_breaking(ask.get("quote") or "") for ask in setup.get("asks") or [])


def card(reading: dict[str, Any], choices: dict[str, str] | None = None) -> dict[str, Any]:
    """The reading as the card shows it: with whether it can be confirmed, and what stands in the way or is left out."""
    made = built(reading, choices)
    units = reading["fields"]["units"]
    reading = {**reading, "fields": {**reading["fields"], "units": {**units, "lines": _units_line(units["lines"])}}}
    return {**reading, "picture": _Builder(reading).picture() if reading["kind"] == "plate" else None, "ready": made.ready, "needs": made.needs, "cannot": made.cannot, "left": made.left,
            "answers": [answer["question"] for answer in made.answers], "choices": dict(choices or {})}
