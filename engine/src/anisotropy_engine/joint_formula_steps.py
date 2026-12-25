"""The equations of a bonded joint of several steps, in the letters it is stated in (ADR-0238).

A joint of one step has one formula (`joint_formula.py`). A joint of several has that formula in every step and one equation where each two steps
meet, for the loads there: the ones `repair/step_lap.py` solves (theory.md Section 16). `stepped_formula` writes them out: what the ends of the
joint set, each step's λ and the load its other adherend would carry in a long overlap, what each row of the matrix says and at which place, its
entries for steps of any length, and what they come down to when the steps are long. The trees are `joint_formula`'s, so the tests put values in
the very entries the engineer reads and compare them with the matrix the solver solves.
"""

from __future__ import annotations

import re
from fractions import Fraction

from .joint_formula import (_WRITTEN, ALIKE, ASSUMED, AT, FORCES, INSTEAD, LOADINGS, MIDDLES, STANDARD, SYMBOLS, _capital, _many, _mul, _names, _sum, _what, Div, Ex, Fn, Lam, Mul, Num, Sum, Sym,
                            symbol, symbol_in, written_plain)

MAX_FORMULA_STEPS = 20
WHOLE_ROWS = 4  # a matrix of up to this many rows is written out in full; one of more is written by its general row
STEP_ENDS = ("lap", "doubler")
LONG = 3  # a step is long when λ times half its length is past this: what is left out is then under half a percent of λ
_RUNNING = "kjn"  # the letters a statement numbers its steps by: the k of "tok"
_ONE, _NONE = Num(Fraction(1)), Num(Fraction(0))


class _Per:
    """A letter that has a value of its own in every step ("tok": t_{o1}, t_{o2}, ...), or one value in all of them ("Ga")."""

    def __init__(self, written: Sym, stem: str, running: str | None) -> None:
        self.base, self.stem, self.times, self.stepped, self.running = written.tex.split("_")[0], stem, written.times, running is not None, running or ""
        self.whole = written

    def at(self, k: int | str) -> Sym:
        if not self.stepped:
            return self.whole
        comma = "," if self.stem and (self.stem[-1].isdigit() or not str(k).isalnum()) else ""
        return Sym(f"{self.base}_{{{self.stem}{comma}{k}}}", self.times)

    @property
    def plain(self) -> Sym:
        """The letter with no step's number."""
        return Sym(f"{self.base}_{{{self.stem}}}" if self.stem else self.base, self.times)

    def half(self) -> _Per:
        return _Per(self.whole.half(), self.stem, self.running if self.stepped else None)


def _per(written: str, other: str | None = None) -> _Per:
    """A stated letter with its step's number taken off: the k of "tok", the 2 of "to2", all of "t_1" where it is no adherend's own number."""
    whole = symbol(written)
    sub = _WRITTEN.fullmatch(written_plain(written).strip())["sub"]
    if len(sub) > 1 and (sub[-1] in "kj" or sub[-1].isdigit() and not sub[:-1].isdigit()):
        return _Per(whole, sub[:-1], sub[-1])
    if len(sub) == 2 and sub.isdigit() or len(sub) == 1 and sub in _RUNNING:  # "t_12": the first adherend's in step 2
        return _Per(whole, sub[:-1], sub[-1])
    twin = other is not None and re.fullmatch(r"\D*\d", written_plain(other).strip()) and written_plain(other).strip()[:-1] == written_plain(written).strip()[:-1]
    if len(sub) == 1 and sub.isdigit() and not twin:
        return _Per(whole, "", sub)
    return _Per(whole, sub, None)


def stepped_formula(count: int, places: tuple[str, ...] = (), ends: str = "lap", symbols: dict[str, str] | None = None, names: dict[str, str] | None = None, alike: str | None = None,
                    load_at: str = "start", middle: str | None = None, loading: str = "along", taken: str = "") -> dict:
    """The equations of a bonded joint of `count` steps in letters. `places` are the letters the statement gives the steps' ends, in order, one more
    than the steps, or none; the rest is `joint_formula`'s. A letter with the step's number in it ("tok", "to1") has a value in every step, and one
    without is the same in all of them; the two thicknesses have one in every step where neither letter says.

    The answer is `joint_formula`'s, with a result's `text` where it has words of its own, and `trees` with each step's `lambda_squared` and
    `long_load`, and the `matrix`, the `right` side and the two of long steps (`matrix_long`, `right_long`) for the loads `unknowns`."""
    stated = {key: value for key, value in (symbols or {}).items() if str(value or "").strip()}
    for key in stated:
        if key not in SYMBOLS:
            raise ValueError(f"{key} is not a letter a formula takes; they are {', '.join(SYMBOLS)}")
    for word, given, choices in (("load_at", load_at, AT), ("loading", loading, LOADINGS), ("alike", alike, (*ALIKE, None)), ("middle", middle, (*MIDDLES, None))):
        if given not in choices:
            raise ValueError(f"{word} is one of {', '.join(str(c) for c in choices if c)}, not {given!r}")
    if ends not in STEP_ENDS:
        raise ValueError("the equations of several steps are written for a lap and for a doubler; one adherend pulled and the other held at one end is written for one step")
    if any(key.endswith((".expansion", ".transverse_modulus")) or key == "temperature_change" for key in stated):
        raise ValueError("a temperature change and the adherends' shear through their thickness are written into the formula of one step, not into the equations of several")
    if not isinstance(count, int) or isinstance(count, bool) or not 2 <= count <= MAX_FORMULA_STEPS:
        raise ValueError(f"the equations of steps are written for 2 to {MAX_FORMULA_STEPS} steps, not {count}")
    places = tuple(str(one).strip() for one in places if str(one).strip())
    if places and (len(places) != count + 1 or len(set(places)) != len(places)):
        raise ValueError(f"{count} steps have {count + 1} ends, each with a letter of its own, not {len(places)}")

    # what each letter of the statement is, and the ones that are ours
    per = {key: _per(value, stated.get({"load_in": "load_out", "load_out": "load_in"}.get(key.partition(".")[0], "") + "." + key.partition(".")[2])) for key, value in stated.items()}
    used: dict[tuple[str, str], str] = {}
    for key, one in per.items():
        what, own = "length" if key == "half_length" else key.partition(".")[2] if key.startswith("load_") else key, (one.base, one.stem)
        if key.endswith(".force") and key == "load_out.force" and per.get("load_in.force") and (per["load_in.force"].base, per["load_in.force"].stem) == own:
            continue
        if used.setdefault(own, what) != what:
            raise ValueError(f"{stated[key]} is stated as two things, {used[own]} and {what}: a letter stands for one")

    def letter_of(one: str) -> tuple[str, str]:
        found = _per(one)
        return found.base, found.stem

    def free(*choices: str, asked: bool = False) -> str:
        return next((one for one in choices if letter_of(one) not in used and (asked or not symbol_in(one, taken))), choices[-1])

    running = next((one.running for one in per.values() if one.running and one.running in _RUNNING), None) or free("k", "j", "n")
    ours: dict[str, _Per] = {}

    def of(key: str, usual: str | None = None, stepped: bool = False) -> _Per:
        if key in per:
            return per[key]
        choice = free(usual or STANDARD[key], *INSTEAD[usual or STANDARD[key]], asked=key == "shear")
        whole = symbol(choice)
        ours[key] = _Per(whole, whole.tex.partition("_")[2].strip("{}"), running if stepped else None)
        return ours[key]

    same = {"modulus": alike in ("modulus", "both"), "thickness": alike in ("thickness", "both")}
    part: dict[str, dict[str, _Per]] = {"load_in": {}, "load_out": {}}
    # neither thickness written with its step's number: a joint of several steps has one in each
    plain_thick = not any(per[key].stepped for key in per if key.endswith(".thickness") and key.startswith("load_"))
    for kind, plain in (("modulus", "G" if loading == "shear" else "E"), ("thickness", "t")):
        named = next((per[f"{side}.{kind}"] for side in part if f"{side}.{kind}" in per), None)
        for side in part:
            key = f"{side}.{kind}"
            if same[kind] and key not in per and named is not None:
                one = named
            else:
                usual = plain if same[kind] else None if loading == "along" or kind == "thickness" else {"load_in": "G_i", "load_out": "G_o"}[side]
                one = of(key, usual, stepped=kind == "thickness")
            if kind == "thickness" and plain_thick and not one.stepped:
                one = _Per(one.whole, one.stem, running)
                if key in per:
                    per[key] = one
            part[side][kind] = one
    if same["modulus"] and "load_in.modulus" in ours:
        ours.pop("load_out.modulus", None)
    if same["thickness"] and "load_in.thickness" in ours:
        ours.pop("load_out.thickness", None)
    glue, bond, load, shear = of("adhesive.shear_modulus"), of("adhesive.thickness"), of("load", "N_xy" if loading == "shear" else "N_x").whole, of("shear").whole
    if middle:
        part[middle]["thickness"], load_one = part[middle]["thickness"].half(), load.half()
    else:
        load_one = load
    if "length" in per and "half_length" not in per:
        whole_length = per["length"]
        half_length = whole_length.half()
    else:
        half_length = of("half_length", stepped=True)
        whole_length = _Per(Sym(half_length.whole.tex, half_length.whole.times * 2), half_length.stem, half_length.running if half_length.stepped else None)

    # the loads at the steps' ends are written of one adherend: the load-out one, unless the statement names the load-in one's alone
    carry = "load_in" if "load_in.force" in per and "load_out.force" not in per else "load_out"
    other = "load_out" if carry == "load_in" else "load_in"
    index = {side: next((per[key].stem[-1:] for key in (f"{side}.thickness", f"{side}.modulus") if key in per and per[key].stem), usual) for side, usual in (("load_in", "i"), ("load_out", "o"))}
    index = index if index["load_in"] != index["load_out"] and not {*index.values()} & {*_RUNNING} else {"load_in": "i", "load_out": "o"}
    taken_letters = {*used, *((one.base, one.stem) for one in ours.values())}
    if f"{carry}.force" in per and (per[f"{carry}.force"].base, per[f"{carry}.force"].stem) != (per["load"].base, per["load"].stem) if "load" in per else f"{carry}.force" in per:
        named = per[f"{carry}.force"]
        force = _Per(named.whole, named.stem, running)
    else:
        base = next((one for one in FORCES if (one, index[carry]) not in taken_letters), FORCES[-1])
        force = _Per(symbol(base + index[carry]), index[carry], running)
    far_base = next((one for one in ("C", "D", "K", "Z") if (one, index[carry]) not in taken_letters and (one, "") not in taken_letters), "C")
    far = _Per(symbol(far_base + index[carry]), index[carry], running)
    lam_is = _Per(symbol(free("lambda", "beta", "mu", asked=True)), "", running)
    entry = next(one for one in ("M", "A", "Q", "Z") if (one, "") not in taken_letters and one not in places)
    right_is = next(one for one in ("R", "B", "S", "V") if (one, "") not in taken_letters and one not in places)
    said = _names(ends, names or {})
    does = lambda side, one, many: many if _many(said[side]) else one  # noqa: E731

    one_e, one_t = part["load_in"]["modulus"].whole == part["load_out"]["modulus"].whole, part["load_in"]["thickness"].at(1) == part["load_out"]["thickness"].at(1)

    def squared(k: int | str) -> Ex:
        if one_e and one_t:
            return Div(Mul((Num(Fraction(2)), glue.at(k))), Mul((part["load_in"]["modulus"].at(k), part["load_in"]["thickness"].at(k), bond.at(k))))
        stiff = [Mul((part[side]["modulus"].at(k), part[side]["thickness"].at(k))) for side in ("load_out", "load_in")]
        return Mul((Div(glue.at(k), bond.at(k)), _sum(*(Div(_ONE, one) for one in stiff))))

    def long_load(k: int | str) -> Ex:
        if one_e and one_t:
            return _mul(load_one, Num(Fraction(1, 2)))
        pick = (lambda p: p["thickness"].at(k)) if one_e else (lambda p: p["modulus"].at(k)) if one_t else (lambda p: Mul((p["modulus"].at(k), p["thickness"].at(k))))
        return Div(Mul((load_one, *(pick(part[carry]).of if isinstance(pick(part[carry]), Mul) else (pick(part[carry]),)))), _sum(pick(part["load_out"]), pick(part["load_in"])))

    lam = lam_is.at
    theta = lambda k: Lam(lam(k), whole_length.at(k))  # noqa: E731
    half_theta = lambda k: Lam(lam(k), half_length.at(k))  # noqa: E731
    # what the ends of the joint set, of the adherend whose loads are written: nothing, or the whole load
    comes_first = load_at == "start"
    zero_first = (carry == "load_out") == comes_first
    edges: tuple[Ex, Ex] = (_NONE, _NONE) if ends == "doubler" and carry == "load_out" else (load_one, load_one) if ends == "doubler" else (_NONE, load_one) if zero_first else (load_one, _NONE)

    def off(k: int | str) -> Ex:  # the entry beside the diagonal that step k gives
        return Div(lam(k), Fn("sinh", theta(k)))

    def row(k: int) -> tuple[dict[int, Ex], Ex]:
        """The equation where steps k and k + 1 meet: what multiplies each unknown, by its place, and the right side."""
        entries: dict[int, Ex] = {k + 1: _sum(Mul((lam(k), Fn("coth", theta(k)))), Mul((lam(k + 1), Fn("coth", theta(k + 1)))))}
        known: list[Ex] = [Mul((lam(j), Fn("tanh", half_theta(j)), far.at(j))) for j in (k, k + 1)]
        for place, step in ((k, k), (k + 2, k + 1)):
            if 2 <= place <= count:
                entries[place] = Sum(((-1, off(step)),))
            elif (edge := edges[0 if place == 1 else 1]) != _NONE:
                known.append(Mul((off(step), edge)))
        return entries, _sum(*known)

    rows = {k: row(k) for k in range(1, count)}
    long_rows = {k: (_sum(lam(k), lam(k + 1)), _sum(Mul((lam(k), far.at(k))), Mul((lam(k + 1), far.at(k + 1))))) for k in rows}

    fo, fi, ta, x = force, _Per(symbol("N" + index[other]), index[other], running), shear.latex(), symbol(free("x", "s", "z", asked=True)).latex()
    named_place = lambda p: places[p - 1] if places else "the joint's start" if p == 1 else "the joint's far end" if p == count + 1 else f"the end of step {p - 1}"  # noqa: E731
    at_place = lambda p: rf"\ \text{{at {named_place(p)}}}"  # noqa: E731
    meets = lambda k: f"{places[k]}, where steps {k} and {k + 1} meet" if places else f"where steps {k} and {k + 1} meet"  # noqa: E731
    cell = lambda r, c: f"{entry}_{{{r}{c}}}" if r < 10 and c < 10 else f"{entry}_{{{r},{c}}}"  # noqa: E731
    right = lambda r: f"{right_is}_{{{r}}}"  # noqa: E731
    first, last = (edges[0].latex(), edges[1].latex())
    unknown = [fo.at(p).latex() for p in range(2, count + 1)]
    k, n = running, f"{running}+1"
    long_when = rf"{half_theta(k).latex()} > {LONG}"
    whole = count - 1 <= WHOLE_ROWS

    def matrix(cells: list[list[str]], rights: list[str]) -> str:
        body = r" \\ ".join(" & ".join(line) for line in cells)
        column = lambda of: rf"\begin{{Bmatrix}} {r' \\ '.join(of)} \end{{Bmatrix}}"  # noqa: E731
        return rf"\begin{{bmatrix}} {body} \end{{bmatrix}} {column(unknown)} = {column(rights)}"

    holds = "Neither adherend's displacement jumps there, so the adhesive's shear strain, and its shear stress with it, is the same on both sides"
    results: list[dict] = [{"label": "At the joint's ends", "latex": [rf"{fo.at(1).latex()} = {first}{at_place(1)}, \qquad {fo.at(count + 1).latex()} = {last}{at_place(count + 1)}"]},
                           {"label": f"In step ${k}$", "latex": [rf"{lam(k).latex()}^2 = {squared(k).latex()}, \qquad {far.at(k).latex()} = {long_load(k).latex()}"]}]
    if whole:
        if count > 2:
            results.append({"label": "The equations", "latex": [matrix([[cell(r, c) for c in range(1, count)] for r in range(1, count)], [right(r) for r in range(1, count)])]})
        for r, (entries, known) in rows.items():
            lines = [f"{cell(r, c)} = {entries[c + 1].latex() if c + 1 in entries else '0'}" for c in range(1, count)] + [f"{right(r)} = {known.latex()}"]
            here = f"at {places[r]}" if places else "there"
            text = f"The adhesive's shear stress at the end of step {r} is the one at the start of step {r + 1}: neither adherend's displacement jumps {here}, so the adhesive's shear strain does not either."
            results.append({"label": f"Row {r}, at {meets(r)}" if places else f"Row {r}, {meets(r)}", "text": text, "latex": lines})
        long_lines = [", \\qquad ".join([*(f"{cell(r, c)} = {long_rows[r][0].latex() if c == r else '0'}" for c in range(1, count)), f"{right(r)} = {long_rows[r][1].latex()}"]) for r in rows]
    else:
        general = [rf"{entry}_{{{k},{k}-1}} = -{off(k).latex()}", rf"{entry}_{{{k},{k}}} = {_sum(Mul((lam(k), Fn('coth', theta(k)))), Mul((lam(n), Fn('coth', theta(n))))).latex()}",
                   rf"{entry}_{{{k},{n}}} = -{off(n).latex()}", rf"{right_is}_{{{k}}} = {_sum(Mul((lam(k), Fn('tanh', half_theta(k)), far.at(k))), Mul((lam(n), Fn('tanh', half_theta(n)), far.at(n)))).latex()}"]
        extra = [f"{right_is}_{{{r}}} \\text{{ also has }} {Mul((off(step), edge)).latex()}" for r, step, edge in ((1, 1, edges[0]), (count - 1, count, edges[1])) if edge != _NONE]
        results.append({"label": f"Row ${k}$, where steps ${k}$ and ${n}$ meet", "text": "The adhesive's shear stress at the end of one step is the one at the start of the next: neither adherend's displacement jumps there, so the adhesive's shear strain does not either. Every entry not written is zero.", "latex": general + extra})
        long_lines = [rf"{entry}_{{{k},{k}}} = {_sum(lam(k), lam(n)).latex()}, \qquad {right_is}_{{{k}}} = {_sum(Mul((lam(k), far.at(k))), Mul((lam(n), far.at(n)))).latex()}"]
    solved = rf"{fo.at(n).latex()} = {Div(_sum(Mul((lam(k), far.at(k))), Mul((lam(n), far.at(n)))), _sum(lam(k), lam(n))).latex()}"
    results.append({"label": f"When every step is long, ${long_when}$", "text": "Every other entry is zero, so each row gives its own load. What is left out is under half a percent of each λ.", "latex": [*long_lines, solved]})

    index_u = {"load_in": index["load_in"], "load_out": index["load_out"]}
    move = next((one for one in ("u", "w", "d") if all((one, index_u[side]) not in used for side in part)), "d")
    sign = "" if carry == "load_out" else "-"
    along = Sym(x)
    away = _sum(whole_length.at(k), (-1, along))
    steps = [
        {"title": "In one step", "text": f"Each step is a lap of its own, with ${x}$ measured from its start. The load {said[carry]} {does(carry, 'carries', 'carry')} follows one equation, and ${far.at(k).latex()}$ is what {does(carry, 'it', 'they')} would carry in the middle of a long step.",
         "latex": [rf"\frac{{d^2{fo.plain.latex()}}}{{d{x}^2}} = {lam(k).latex()}^2\left({fo.plain.latex()} - {far.at(k).latex()}\right), \qquad {ta} = {sign}\frac{{d{fo.plain.latex()}}}{{d{x}}}"]},
        {"title": "Its solution, from the loads at its two ends", "text": f"${fo.at(k).latex()}$ is the load at the step's start and ${fo.at(n).latex()}$ the one at its end.",
         "latex": [rf"{fo.plain.latex()} = {far.at(k).latex()} + \frac{{\left({fo.at(k).latex()} - {far.at(k).latex()}\right)\sinh({lam(k).latex()}\left({away.latex()}\right)) + \left({fo.at(n).latex()} - {far.at(k).latex()}\right)\sinh({lam(k).latex()} {x})}}{{\sinh({theta(k).latex()})}}"]},
        {"title": "The shear stress at its two ends", "text": "The shear stress is the load's slope.",
         "latex": [rf"{ta}\big|_{{\text{{start}}}} = {sign}{lam(k).latex()}\left(\frac{{{fo.at(n).latex()} - {far.at(k).latex()}}}{{\sinh({theta(k).latex()})}} - \left({fo.at(k).latex()} - {far.at(k).latex()}\right)\coth({theta(k).latex()})\right)",
                   rf"{ta}\big|_{{\text{{end}}}} = {sign}{lam(k).latex()}\left(\left({fo.at(n).latex()} - {far.at(k).latex()}\right)\coth({theta(k).latex()}) - \frac{{{fo.at(k).latex()} - {far.at(k).latex()}}}{{\sinh({theta(k).latex()})}}\right)"]},
        {"title": "Where two steps meet", "text": f"{holds}. With ${move}$ each adherend's displacement:",
         "latex": [rf"{ta} = \frac{{{glue.whole.latex()}}}{{{bond.whole.latex()}}}\left({move}_{{{index_u['load_out']}}} - {move}_{{{index_u['load_in']}}}\right), \qquad {ta}\big|_{{\text{{end of step }} {k}}} = {ta}\big|_{{\text{{start of step }} {n}}}"]},
        {"title": "The row of the matrix", "text": "Put the two shear stresses in, and collect what multiplies each load.",
         "latex": [rf"-{off(k).latex()}\,{fo.at(k).latex()} + \left({_sum(Mul((lam(k), Fn('coth', theta(k)))), Mul((lam(n), Fn('coth', theta(n))))).latex()}\right){fo.at(n).latex()} - {off(n).latex()}\,{fo.at(f'{running}+2').latex()} = "
                   rf"{_sum(Mul((lam(k), Fn('tanh', half_theta(k)), far.at(k))), Mul((lam(n), Fn('tanh', half_theta(n)), far.at(n)))).latex()}",
                   rf"\coth 2z - \frac{{1}}{{\sinh 2z}} = \tanh z"]},
        {"title": "Long steps", "text": f"At ${half_theta(k).latex()} = {LONG}$ the hyperbolic terms are already within half a percent of what they come to.",
         "latex": [rf"{long_when}: \qquad \coth({theta(k).latex()}) \to 1, \qquad \frac{{1}}{{\sinh({theta(k).latex()})}} \to 0, \qquad \tanh({half_theta(k).latex()}) \to 1"]},
    ]

    where = lambda p: f"at {places[p - 1]}" if places else "at the joint's start" if p == 1 else "at its far end"  # noqa: E731
    subject, none, all_of = _capital(said[carry]), does(carry, "carries", "carry") + " nothing", "the whole load"
    if ends == "doubler":
        lead_ends = f"{subject} {none} {where(1)} and {where(count + 1)}" if carry == "load_out" else f"{subject} {does(carry, 'carries', 'carry')} {all_of} {where(1)} and {where(count + 1)}"
        far_side = f"{_capital(said['load_out'])} {does('load_out', 'ends', 'end')} at both ends of the joint, and {said['load_in']} {does('load_in', 'runs', 'run')} on past both with the whole load."
    else:
        begins, stops = (1, count + 1) if zero_first else (count + 1, 1)
        lead_ends = f"{subject} {none} {where(begins)} and {all_of} {where(stops)}"
        into, onto = (1, count + 1) if comes_first else (count + 1, 1)
        far_side = f"The load is taken to come in {where(into)} through {said['load_in']} and to leave {where(onto)} through {said['load_out']}. The other way round, the two ends change places."
    lead = f"{lead_ends}; each row says the adhesive's shear stress does not jump where two steps meet" if count > 2 else f"{lead_ends}; the one equation says the adhesive's shear stress does not jump where the two steps meet"
    listed = [f"row {r} is at {places[r]}, between steps {r} and {r + 1}" if places else f"row {r} is between steps {r} and {r + 1}" for r in rows] if whole else []
    why = f"{_capital('; '.join(listed)) + '. ' if listed else ''}{holds}."

    kept = [(key, one, False) for key, one in per.items() if not key.endswith(".force")] + [(key, one, True) for key, one in ours.items()]
    given: list[dict] = []
    for key, one, mine in kept:
        kind = key.partition(".")[2]
        shared = kind in ("modulus", "thickness") and sum(q.partition(".")[2] == kind and s.at(k) == one.at(k) for q, s, _ in kept) > 1
        text = _what(key, said, loading, shared or same.get(kind, False), middle)
        text = {"half_length": "half of each step's length", "length": "each step's length"}.get(key, text)
        line = {"latex": one.at(k).latex(), "what": f"{text}{f' in step ${k}$' if one.stepped and key not in ('half_length', 'length') else ''}", "ours": mine}
        if all(line["latex"] != row["latex"] for row in given):
            given.append(line)
    bonded = f", of {'half of ' if middle == carry else ''}one bond" if middle else ""
    given += [{"latex": fo.at(k).latex(), "what": f"the load in {said[carry]} at the start of step ${k}$, per unit width{bonded}", "ours": f"{carry}.force" not in per},
              {"latex": lam(k).latex(), "what": f"how fast the load passes over in step ${k}$, one over a length", "ours": True},
              {"latex": far.at(k).latex(), "what": f"the load {said[carry]} would carry in the middle of step ${k}$ were it long", "ours": True}]
    results[0]["text"] = far_side
    notes = []
    if middle:
        notes.append(f"The load and {said[middle]} are the whole joint's: each bond takes half of both, and the loads above are one bond's.")
    notes.append(f"The steps are numbered from the joint's start, and each has one value of every letter with the index ${k}$.")
    if plain_thick and any(f"{side}.thickness" in per for side in part):
        notes.append(f"The message gives the thicknesses no step's number, so each is taken as one value in every step, with the index ${k}$ added.")
    trees = {"lambda_squared": [squared(j) for j in range(1, count + 1)], "long_load": [long_load(j) for j in range(1, count + 1)], "lambda": [lam(j) for j in range(1, count + 1)], "far": [far.at(j) for j in range(1, count + 1)],
             "matrix": [[rows[r][0].get(c + 1) for c in range(1, count)] for r in rows], "right": [rows[r][1] for r in rows], "matrix_long": [long_rows[r][0] for r in rows], "right_long": [long_rows[r][1] for r in rows],
             "carry": carry, "ends": edges, "unknowns": [fo.at(p) for p in range(2, count + 1)]}
    peak = "Once the loads where the steps meet are known, each step's solution gives the shear stress anywhere in it. It is largest at an end of one of the steps, and the values say which."
    return {"lead": lead, "peak": peak, "why": why, "results": results, "steps": steps, "given": given, "notes": notes, "assumed": ASSUMED + " The adhesive is one of the same thickness and stiffness in every step.",
            "ends": ends, "said": {key: _what(key, said, loading, False, middle) for key in stated}, "trees": trees}
