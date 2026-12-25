"""The formula a bonded joint is worked with, in the letters it is stated in (ADR-0184 amendment 38).

One step of the stepped lap's shear-lag model (`repair/step_lap.py`, theory.md Section 16) has a closed form. `joint_formula` writes that form
out for a joint stated in letters and no values: the governing equation, the end conditions, the load in each adherend, the adhesive's shear
stress along the bond, at its ends and at its largest, with each step it follows from. Nothing is a number here, and no value is put in place of
a letter. Three joints are written:

    lap       each adherend ends at one end of the bond, and the whole load goes from one into the other
    doubler   the load-out adherend ends at both ends of the bond, and the load-in one runs on past both
    anchor    both adherends end at one end of the bond; at the other the load-in one is pulled and the load-out one is held

A formula is a small tree of sums, products and quotients (`Ex`), which writes itself as LaTeX (`latex`) and gives its value for values of its
letters (`value`): the tests put values in the very tree the engineer reads and compare it with `joint_report`'s answer, so what is shown is what
the solver works with."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from fractions import Fraction

from .joint import OTHER_SHARE
from .repair.step_lap import ADHEREND_SHARE, Adhesive, Step, step_constants, with_adherend_shear
from .units import UNIT_SYSTEMS

ENDS = ("lap", "doubler", "anchor")
LOADINGS = ("along", "shear")
AT = ("start", "end")
ORIGINS = ("middle", "start")
MIDDLES = ("load_in", "load_out")
ALIKE = ("modulus", "thickness", "both")

# The letters a joint may be stated in, by what each is; the ones a formula needs and the statement gives none for are the standard ones below.
SYMBOLS = {
    "load": "the load per unit width", "half_length": "half the bond's length", "length": "the bond's length",
    "load_in.modulus": "the load-in adherend's modulus", "load_in.thickness": "the load-in adherend's thickness",
    "load_out.modulus": "the load-out adherend's modulus", "load_out.thickness": "the load-out adherend's thickness",
    "adhesive.shear_modulus": "the adhesive's shear modulus", "adhesive.thickness": "the adhesive's thickness",
    "load_in.force": "the load the load-in adherend carries", "load_out.force": "the load the load-out adherend carries",
    "shear": "the adhesive's shear stress", "temperature_change": "the change of temperature",
    "load_in.expansion": "the load-in adherend's coefficient of thermal expansion", "load_out.expansion": "the load-out adherend's coefficient of thermal expansion",
    "load_in.transverse_modulus": "the load-in adherend's transverse shear modulus", "load_out.transverse_modulus": "the load-out adherend's transverse shear modulus",
}
STANDARD = {"load": "N_x", "half_length": "c", "load_in.modulus": "E_i", "load_in.thickness": "t_i", "load_out.modulus": "E_o", "load_out.thickness": "t_o",
            "adhesive.shear_modulus": "G_a", "adhesive.thickness": "t_a", "shear": "tau_a", "temperature_change": "ΔT", "load_in.expansion": "α_i", "load_out.expansion": "α_o"}
# a usual letter the statement already uses for something else gives way to the next of these it does not use
INSTEAD = {"N_x": ("F_x", "P_x", "Q_x"), "N_xy": ("F_xy", "P_xy", "Q_xy"), "c": ("h", "b", "s"), "E": ("E_ad", "Y"), "G": ("G_ad", "S"), "t": ("t_ad", "h"),
           "E_i": ("E_in",), "E_o": ("E_out",), "G_i": ("G_in",), "G_o": ("G_out",), "t_i": ("t_in",), "t_o": ("t_out",), "G_a": ("G_adh",), "t_a": ("t_adh",),
           "tau_a": ("tau_adh",), "ΔT": ("ΔT_0",), "α_i": ("α_in",), "α_o": ("α_out",)}
FORCES = ("N", "F", "P", "Q", "S")

_GREEK = {"alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "eta": "η", "lambda": "λ", "tau": "τ", "sigma": "σ", "mu": "μ", "Delta": "Δ", "ell": "ℓ"}
_TEX = {"α": r"\alpha", "β": r"\beta", "γ": r"\gamma", "δ": r"\delta", "η": r"\eta", "λ": r"\lambda", "τ": r"\tau", "σ": r"\sigma", "μ": r"\mu", "Δ": r"\Delta ", "ℓ": r"\ell"}
_WRITTEN = re.compile(r"(?P<times>\d{1,2})?(?P<delta>Δ)?(?P<base>[A-Za-zαβγδηλτσμℓ])(?P<sub>[A-Za-z0-9]{0,6})")


# ------------------------------------------------------------------------------------------- a formula as a tree

class Ex:
    """A formula: written as LaTeX, and worked for values of its letters."""

    def latex(self) -> str:
        raise NotImplementedError

    def value(self, given: dict[str, float]) -> float:
        raise NotImplementedError


@dataclass(frozen=True)
class Sym(Ex):
    """A letter, times a whole number or a fraction where it is stated so ("2t", half of "t")."""
    tex: str
    times: Fraction = Fraction(1)

    def latex(self) -> str:
        over, under = self.times.numerator, self.times.denominator
        top = f"{'' if over == 1 else over}{self.tex}"
        return top if under == 1 else rf"\tfrac{{{top}}}{{{under}}}"

    def value(self, given: dict[str, float]) -> float:
        return given[self.tex] * float(self.times)

    def half(self) -> Sym:
        return Sym(self.tex, self.times / 2)


@dataclass(frozen=True)
class Num(Ex):
    of: Fraction

    def latex(self) -> str:
        return str(self.of) if self.of.denominator == 1 else rf"\tfrac{{{self.of.numerator}}}{{{self.of.denominator}}}"

    def value(self, given: dict[str, float]) -> float:
        return float(self.of)


@dataclass(frozen=True)
class Sum(Ex):
    """Terms, each with its sign."""
    terms: tuple[tuple[int, Ex], ...]

    def latex(self) -> str:
        out = ""
        for k, (sign, term) in enumerate(self.terms):
            out += ("-" if sign < 0 else "" if k == 0 else "+") if k == 0 else (" - " if sign < 0 else " + ")
            out += term.latex()
        return out

    def value(self, given: dict[str, float]) -> float:
        return sum(sign * term.value(given) for sign, term in self.terms)


@dataclass(frozen=True)
class Mul(Ex):
    of: tuple[Ex, ...]

    def latex(self) -> str:
        return r"\,".join(rf"\left({ex.latex()}\right)" if isinstance(ex, Sum) else ex.latex() for ex in self.of)

    def value(self, given: dict[str, float]) -> float:
        return math.prod(ex.value(given) for ex in self.of)


@dataclass(frozen=True)
class Div(Ex):
    over: Ex
    under: Ex

    def latex(self) -> str:
        return rf"\frac{{{self.over.latex()}}}{{{self.under.latex()}}}"

    def value(self, given: dict[str, float]) -> float:
        return self.over.value(given) / self.under.value(given)


@dataclass(frozen=True)
class Fn(Ex):
    name: str  # sinh, cosh, tanh, coth
    at: Ex

    def latex(self) -> str:
        inner = self.at.latex()
        return rf"\{self.name}({inner})" if isinstance(self.at, (Sum, Mul)) else rf"\{self.name}{{{inner}}}"

    def value(self, given: dict[str, float]) -> float:
        at = self.at.value(given)
        return 1 / math.tanh(at) if self.name == "coth" else getattr(math, self.name)(at)


def _mul(*of: Ex) -> Ex:
    """A product, with the numbers in it put on its first letter: half of N_x is written as one quotient."""
    number = math.prod((ex.of for ex in of if isinstance(ex, Num)), start=Fraction(1))
    kept = tuple(ex for ex in of if not isinstance(ex, Num))
    first = next((k for k, ex in enumerate(kept) if isinstance(ex, Sym)), None)
    if number != 1:
        kept = (Num(number), *kept) if first is None else (*kept[:first], Sym(kept[first].tex, kept[first].times * number), *kept[first + 1:])
    return kept[0] if len(kept) == 1 else Mul(kept) if kept else Num(Fraction(1))


@dataclass(frozen=True)
class Lam(Ex):
    """λ times a length: "λc", "2λc", "λL/2"."""
    of: Sym
    length: Sym

    def latex(self) -> str:
        return Sym(rf"{self.of.tex} {self.length.tex}", self.length.times).latex()

    def value(self, given: dict[str, float]) -> float:
        return self.of.value(given) * self.length.value(given)


def _sum(*terms: Ex | tuple[int, Ex]) -> Sum:
    return Sum(tuple(term if isinstance(term, tuple) else (1, term) for term in terms))


# ------------------------------------------------------------------------------------------- the letters

def written_plain(text: str) -> str:
    """Letters as they are compared: "E_o", "E_{o}" and "Eo" are one, "tau_a" and "τa" are one, and "Delta T" is ΔT."""
    out = re.sub(rf"\\(?=(?:{'|'.join(_GREEK)})(?![a-z]))", "", str(text))
    for word, letter in _GREEK.items():
        out = re.sub(rf"(?<![A-Za-z]){word}(?=[_\s\W]|$|[A-Z])\s*" if word in ("Delta", "delta") else rf"(?<![A-Za-z]){word}(?![a-z])", letter, out)
    return re.sub(r"(?<=[Δ])\s+(?=[A-Z])", "", re.sub(r"[_{}]", "", out)).replace("δT", "ΔT")


def symbol(written: str) -> Sym:
    """One letter as the joint is stated in it ("Eo", "t_1", "2Nx", "ΔT"), or a ValueError where it is not one."""
    found = _WRITTEN.fullmatch(written_plain(written).strip())
    if found is None:
        raise ValueError(f"{written!r} is not one letter with its index, such as Eo, t_1 or Nx")
    base = _TEX.get(found["base"], found["base"])
    return Sym(f"{_TEX['Δ'] if found['delta'] else ''}{base}{f'_{{{found['sub']}}}' if found['sub'] else ''}", Fraction(int(found["times"] or 1)))


def symbol_in(written: str, sentence: str) -> bool:
    """Whether a sentence writes that letter: on its own, or with a number before it."""
    plain = re.sub(r"^\d+", "", written_plain(written).strip())
    return bool(plain) and re.search(rf"(?<![A-Za-zα-ωΔ]){re.escape(plain)}(?![A-Za-z0-9])", written_plain(sentence)) is not None


# ------------------------------------------------------------------------------------------- the formula

ASSUMED = ("Each adherend only stretches along the load, evenly through its thickness, and the adhesive only shears, evenly through its thickness; both are linear elastic. "
           "Bending of the joint and peel are not in it.")


def _index(stated: dict[str, str], side: str) -> str:
    """The index an adherend's own letters carry ("o" of Eo and to), for the load it carries where the statement names none."""
    for key in (f"{side}.thickness", f"{side}.modulus"):
        found = _WRITTEN.fullmatch(written_plain(stated.get(key, "")).strip())
        if found and found["sub"]:
            return found["sub"][-1]
    return {"load_in": "i", "load_out": "o"}[side]


def _names(ends: str, names: dict[str, str]) -> dict[str, str]:
    usual = {"load_in": "the part under the doubler", "load_out": "the doubler"} if ends == "doubler" else {"load_in": "the load-in adherend", "load_out": "the load-out adherend"}
    said = {side: re.sub(r"^(?:the|a|an)\s+", "", str(names.get(side) or "").strip(), flags=re.IGNORECASE) for side in usual}
    return {side: f"the {said[side]}" if said[side] else usual[side] for side in usual}


_MANY = re.compile(r"(?:[^\Wsui]|[aeio]e)s$|\band\b", re.IGNORECASE)  # "straps", "plies", "the skin and the frame"; not "truss" or "chassis"
_AFTER = re.compile(r"\s+(?:on|of|at|with|in|under|above|below|between|that|which|to|from|by|over)\s", re.IGNORECASE)


def _many(name: str) -> bool:
    """Whether a name is of several ("the two straps on its faces"), so the words about it are said of several."""
    return _MANY.search(_AFTER.split(name)[0]) is not None


def _whose(name: str) -> str:
    return f"{name}'" if name.endswith("s") else f"{name}'s"


def joint_formula(ends: str = "lap", symbols: dict[str, str] | None = None, names: dict[str, str] | None = None, alike: str | None = None, load_at: str = "start",
                  origin: str = "middle", middle: str | None = None, loading: str = "along", share: Fraction = Fraction(1, 3), taken: str = "") -> dict:
    """The formula of a bonded joint of one step in letters. `symbols` are the statement's own, by `SYMBOLS`; `alike` says the two adherends have one
    modulus, one thickness or both, where the statement says so in words; `load_at` is the end of the bond the load comes in at, `origin` where x is
    measured from, `middle` the adherend with one of the other on each face, its letters and the load the whole joint's, and `share` the part of each
    adherend's thickness that shears with the bond where transverse shear moduli are stated. `taken` is the statement itself: no letter of ours is one
    it writes, so that no letter stands for two things.

    The answer: `lead`, `given` (each letter, what it is, and whether it is ours), `results` and `steps` (each with its words and its LaTeX), `ends`
    and `peak` said in words, `said` (what each letter stated is), and `trees`, the formulas themselves (`load_in`, `load_out`, `shear`, `peak`, `lambda_squared`), which the page is not sent."""
    stated = {key: value for key, value in (symbols or {}).items() if str(value or "").strip()}
    for key in stated:
        if key not in SYMBOLS:
            raise ValueError(f"{key} is not a letter a formula takes; they are {', '.join(SYMBOLS)}")
    for word, given, choices in (("ends", ends, ENDS), ("load_at", load_at, AT), ("origin", origin, ORIGINS), ("loading", loading, LOADINGS), ("alike", alike, (*ALIKE, None)),
                                 ("middle", middle, (*MIDDLES, None))):
        if given not in choices:
            raise ValueError(f"{word} is one of {', '.join(str(c) for c in choices if c)}, not {given!r}")
    heated = any(key in stated for key in ("temperature_change", "load_in.expansion", "load_out.expansion"))
    crossed = any(key.endswith("transverse_modulus") for key in stated)
    if heated and (ends == "anchor" or loading == "shear"):
        raise ValueError("a temperature change is written into a lap's or a doubler's formula under a load along it, and not into this one")
    if crossed and not all(f"{side}.transverse_modulus" in stated for side in ("load_in", "load_out")):
        raise ValueError("a formula with transverse shear takes both adherends' transverse shear moduli")

    used: dict[str, str] = {}  # each letter of the statement and what it stands for; one letter is both adherends' where they are alike
    for key, value in stated.items():
        tex, what = symbol(value).tex, "length" if key == "half_length" else key.partition(".")[2] if key.startswith("load_") else key
        if key in ("load_in.force", "load_out.force") and tex in [symbol(stated[k]).tex for k in ("load", "load_in.force") if k in stated and k != key]:
            continue  # the whole load, or the other's: what one part carries along the bond then has a letter of its own, below
        if used.setdefault(tex, what) != what:
            raise ValueError(f"{value} is stated as two things, {used[tex]} and {what}: a letter stands for one")
    stated = {key: value for key, value in stated.items() if not key.endswith(".force") or used.get(symbol(value).tex) == "force" and
              not (key == "load_out.force" and stated.get("load_in.force") and symbol(value) == symbol(stated["load_in.force"]))}

    def free(*choices: str, asked: bool = False) -> str:
        """The first of our letters that the statement does not use; `asked` allows one it only writes, as the name of what it asks for."""
        return next((one for one in choices if symbol(one).tex not in used and (asked or not symbol_in(one, taken))), choices[-1])

    ours: dict[str, str] = {}

    def of(key: str, standard: str | None = None) -> Sym:
        if key in stated:
            return symbol(stated[key])
        usual = standard or STANDARD[key]
        ours[key] = free(usual, *INSTEAD[usual], asked=key == "shear")
        return symbol(ours[key])

    lam_is, here = symbol(free("lambda", "beta", "mu", asked=True)), symbol(free("x", "s", "z", asked=True))

    same = {"modulus": alike in ("modulus", "both"), "thickness": alike in ("thickness", "both")}
    part: dict[str, dict[str, Sym]] = {"load_in": {}, "load_out": {}}
    for kind, plain in (("modulus", "G" if loading == "shear" else "E"), ("thickness", "t")):
        named = next((stated[f"{side}.{kind}"] for side in part if f"{side}.{kind}" in stated), None)
        for side in part:
            key = f"{side}.{kind}"
            if same[kind] and key not in stated:
                part[side][kind] = symbol(named) if named else of(key, plain)
            else:
                part[side][kind] = of(key, None if loading == "along" or kind == "thickness" else {"load_in": "G_i", "load_out": "G_o"}[side])
    if same["modulus"] and "load_in.modulus" in ours:
        ours.pop("load_out.modulus", None)
    if same["thickness"] and "load_in.thickness" in ours:
        ours.pop("load_out.thickness", None)
    glue, bond, load, shear = of("adhesive.shear_modulus"), of("adhesive.thickness"), of("load", "N_xy" if loading == "shear" else "N_x"), of("shear")
    # one bond of a joint with an adherend on each face: half the middle's thickness, and half the load on the whole
    if middle:
        part[middle]["thickness"], load_one = part[middle]["thickness"].half(), load.half()
    else:
        load_one = load
    if "length" in stated and "half_length" not in stated:
        whole = symbol(stated["length"])
        half = whole.half()
    else:
        half = of("half_length")
        whole = Sym(half.tex, half.times * 2)
    index = {side: _index(stated, side) for side in part}
    index = index if index["load_in"] != index["load_out"] else {"load_in": "i", "load_out": "o"}
    ours_for = [side for side in part if f"{side}.force" not in stated]  # both in one letter, the first the statement leaves free for both
    not_free = {*used, *(symbol(one).tex for one in ours.values())}
    letter = next((one for one in FORCES if all(symbol(one + index[side]).tex not in not_free for side in ours_for)), FORCES[-1])
    force = {side: symbol(letter + index[side] if side in ours_for else stated[f"{side}.force"]) for side in part}
    said = _names(ends, names or {})
    does = {side: (lambda one, many, side=side: many if _many(said[side]) else one) for side in part}
    into, onto = does["load_in"], does["load_out"]

    e_in, t_in, e_out, t_out = part["load_in"]["modulus"], part["load_in"]["thickness"], part["load_out"]["modulus"], part["load_out"]["thickness"]
    one_e, one_t = e_in == e_out, t_in == t_out
    s_in, s_out = Mul((e_in, t_in)), Mul((e_out, t_out))
    half_each = Num(Fraction(1, 2))

    def portion(over: str) -> Ex:
        """One adherend's stiffness over the two's together, what is common to both taken out."""
        if one_e and one_t:
            return half_each
        top, other = (part[over], part["load_out" if over == "load_in" else "load_in"])
        pick = (lambda p: p["thickness"]) if one_e else (lambda p: p["modulus"]) if one_t else (lambda p: Mul((p["modulus"], p["thickness"])))
        return Div(pick(top), _sum(pick(part["load_out"]), pick(part["load_in"])) if over == "load_out" else _sum(pick(top), pick(other)))

    # the bond's stiffness in shear, the adherends' own shear through their thickness in series where it is stated
    if crossed:
        through = {side: symbol(stated[f"{side}.transverse_modulus"]) for side in part}
        k = Div(Num(Fraction(1)), _sum(Div(bond, glue), *(Div(_mul(Num(share), part[side]["thickness"]), through[side]) for side in ("load_out", "load_in"))))
        k_tex = free("k", "K", "q", asked=True)
    else:
        k, k_tex = Div(glue, bond), Div(glue, bond).latex()
    if one_e and one_t:
        squared: Ex = Div(Mul((Num(Fraction(2)), glue)), Mul((e_in, t_in, bond))) if not crossed else Div(Mul((Num(Fraction(2)), Sym(k_tex))), Mul((e_in, t_in)))
    else:
        squared = Mul((k if not crossed else Sym(k_tex), _sum(Div(Num(Fraction(1)), s_out), Div(Num(Fraction(1)), s_in))))

    lam_half, lam_whole = Lam(lam_is, half), Lam(lam_is, whole)
    if origin == "middle":
        along, from_start, to_end = here, _sum(here, half), _sum(half, (-1, here))
        at_start, at_end = f"{here.tex} = -{half.latex()}", f"{here.tex} = {half.latex()}"
    else:
        along, from_start, to_end = _sum(here, (-1, half)), here, _sum(whole, (-1, here))
        at_start, at_end = f"{here.tex} = 0", f"{here.tex} = {whole.latex()}"
    lam = lambda ex: Lam(lam_is, ex) if isinstance(ex, Sym) else Mul((lam_is, ex))  # noqa: E731
    even = Div(Fn("cosh", lam(along)), Fn("cosh", lam_half))
    odd = Div(Fn("sinh", lam(along)), Fn("sinh", lam_half))
    even_slope = Div(Fn("sinh", lam(along)), Fn("cosh", lam_half))
    odd_slope = Div(Fn("cosh", lam(along)), Fn("sinh", lam_half))
    one = Num(Fraction(1))
    comes, goes = (at_start, at_end) if load_at == "start" else (at_end, at_start)
    sign = 1 if load_at == "start" else -1

    # what the load-out adherend would carry in a bond so long that its ends do not matter
    long_bond: Ex = _mul(load_one, portion("load_out"))
    if heated:
        change, a_in, a_out = of("temperature_change"), of("load_in.expansion"), of("load_out.expansion")
        heated = a_in != a_out  # one coefficient on both sides stretches both alike, and the temperature leaves the formula
        warm = Mul((_sum(a_in, (-1, a_out)), change, Div(Mul((s_in, s_out)), _sum(s_out, s_in)) if not (one_e and one_t) else Div(s_in, Num(Fraction(2)))))
        long_bond = _sum(long_bond, warm) if heated else long_bond
    balanced = one_e and one_t and not heated
    steady = Sym(r"\bar{" + force["load_out"].tex + "}")
    extra: dict[str, Ex] = {}
    peak_at: str

    if ends == "doubler":
        level: Ex = steady if heated else long_bond
        if heated:
            extra[steady.tex] = long_bond
        out = _mul(level, _sum(one, (-1, even)))
        if heated:
            inn: Ex = _sum(load_one, (-1, force["load_out"]))
        elif balanced:
            inn = _mul(load_one, half_each, _sum(one, even))
        else:
            pick = (lambda p: p["thickness"]) if one_e else (lambda p: p["modulus"]) if one_t else (lambda p: Mul((p["modulus"], p["thickness"])))
            inn = _mul(load_one, Div(_sum(pick(part["load_in"]), Mul((pick(part["load_out"]), even))), _sum(pick(part["load_in"]), pick(part["load_out"]))))
        tau: Ex = Sum(((-1, _mul(level, lam_is, even_slope)),))
        largest = _mul(level, lam_is, Fn("tanh", lam_half))
        at = {at_start: largest, at_end: Sum(((-1, largest),))}
        peak_at = f"at both ends of the bond, ${at_start}$ and ${at_end}$, the other way at each"
        why = f"There {said['load_out']} {onto('carries', 'carry')} nothing and {said['load_in']} {into('carries', 'carry')} the whole load, so their stretch differs the most; toward the middle both stretch alike and the adhesive carries less."
        lead = f"The adhesive's shear stress is largest at both ends of {said['load_out']}"
        total: Ex = load_one
        conditions = [(at_start, force["load_out"], Num(Fraction(0))), (at_end, force["load_out"], Num(Fraction(0)))]
        said_ends = f"{_capital(said['load_out'])} {onto('ends', 'end')} at both ends of the bond, so {onto('it carries', 'they carry')} nothing there, and {said['load_in']} {into('carries', 'carry')} the whole load at each."
    elif ends == "lap":
        half_load = Sym(load_one.tex, load_one.times / 2)
        if balanced:
            out = _mul(half_load, Sum(((1, one), (sign, odd))))
            inn = _mul(half_load, Sum(((1, one), (-sign, odd))))
            tau = _mul(half_load, lam_is, odd_slope)
            tau = tau if sign > 0 else Sum(((-1, tau),))
            largest = _mul(half_load, lam_is, Fn("coth", lam_half))
            at = {at_start: largest if sign > 0 else Sum(((-1, largest),)), at_end: largest if sign > 0 else Sum(((-1, largest),))}
            peak_at = f"at both ends of the bond, ${at_start}$ and ${at_end}$"
            lead = "The adhesive's shear stress is largest at both ends of the bond"
        else:
            extra[steady.tex] = long_bond
            off = _sum(half_load, (-1, steady))
            out = Sum(((1, steady), (1, Mul((off, even))), (sign, Mul((half_load, odd)))))
            inn = _sum(load_one, (-1, force["load_out"]))
            tau = Mul((lam_is, Sum(((1, Mul((off, even_slope))), (sign, Mul((half_load, odd_slope)))))))
            near = Mul((lam_is, Sum(((1, Mul((half_load, Fn("coth", lam_half)))), (1, Mul((_sum(steady, (-1, half_load)), Fn("tanh", lam_half))))))))
            far = Mul((lam_is, Sum(((1, Mul((half_load, Fn("coth", lam_half)))), (-1, Mul((_sum(steady, (-1, half_load)), Fn("tanh", lam_half))))))))
            both = {comes: near, goes: far}
            at = {place: both[place] if sign > 0 else Sum(((-1, both[place]),)) for place in (at_start, at_end)}
            largest = near
            stiff_out, stiff_in = _stiffer(part, one_e, one_t)
            if heated:
                peak_at = "at one of the bond's ends: the larger of the two values there, which the sign and the size of the temperature change decide"
                lead = "The adhesive's shear stress is largest at one end of the bond"
            else:
                peak_at = f"at ${comes}$, where the load comes in, when ${stiff_out} > {stiff_in}$, and at ${goes}$ when it is smaller; the two are equal when the adherends are as stiff as each other"
                lead = "The adhesive's shear stress is largest at the end of the bond where the less stiff adherend carries the whole load"
        why = "At each end one adherend carries the whole load and the other none, so their stretch differs the most there and the adhesive shears the most."
        total = load_one
        zero = Num(Fraction(0))
        conditions = [(comes, force["load_out"], zero), (goes, force["load_out"], load_one)]
        conditions = conditions if load_at == "start" else conditions[::-1]
        said_ends = f"{_capital(said['load_in'])} {into('carries', 'carry')} the whole load where it comes in and nothing at {into('its', 'their')} own end; {said['load_out']} the other way round."
    else:
        toward = to_end if load_at == "start" else from_start
        grow = Div(Fn("sinh", lam(toward)), Fn("sinh", lam_whole))
        out = Sum(((-1, _mul(load_one, grow)),))
        inn = _mul(load_one, grow)
        size = _mul(load_one, lam_is, Div(Fn("cosh", lam(toward)), Fn("sinh", lam_whole)))
        tau = size if load_at == "start" else Sum(((-1, size),))
        largest = _mul(load_one, lam_is, Fn("coth", lam_whole))
        least = Div(_mul(load_one, lam_is), Fn("sinh", lam_whole))
        at = {comes: largest if sign > 0 else Sum(((-1, largest),)), goes: least if sign > 0 else Sum(((-1, least),))}
        at = {place: at[place] for place in (at_start, at_end)}
        peak_at = f"at ${comes}$, where {said['load_in']} {into('is', 'are')} pulled and {said['load_out']} {onto('is', 'are')} held"
        lead = f"The adhesive's shear stress is largest where {said['load_in']} {into('is', 'are')} pulled and {said['load_out']} {onto('is', 'are')} held"
        why = "The load goes in and is stopped at the same end of the bond, so most of it passes through the adhesive nearest to that end, and the far end is free."
        total = Num(Fraction(0))
        zero = Num(Fraction(0))
        conditions = [(comes, force["load_out"], Sum(((-1, load_one),))), (goes, force["load_out"], zero)]
        conditions = conditions if load_at == "start" else conditions[::-1]
        said_ends = f"Where the load comes in, {said['load_out']} {onto('is', 'are')} pushed with the whole load by what holds {onto('it', 'them')}; at the far end both are free."

    fo, fi, ta = force["load_out"].latex(), force["load_in"].latex(), shear.latex()
    index = {side: force[side].tex.split("_", 1)[1].strip("{}") if "_" in force[side].tex else {"load_in": "i", "load_out": "o"}[side] for side in part}
    index = index if index["load_in"] != index["load_out"] else {"load_in": "i", "load_out": "o"}
    move = next((one for one in (("v", "w", "d") if loading == "shear" else ("u", "w", "d")) if all(f"{one}_{{{index[side]}}}" not in used for side in part)), "d")
    uo, ui = f"{move}_{{{index['load_out']}}}", f"{move}_{{{index['load_in']}}}"
    given_extra = {side: rf" + {(a_in if side == 'load_in' else a_out).latex()}\,{change.latex()}" if heated else "" for side in part}
    moves = "slide along the load" if loading == "shear" else "displacement"
    stretch = "shears" if loading == "shear" else "stretches"
    steps = [
        {"title": "Balance of a short length", "text": f"What {said['load_out']} {onto('gains', 'gain')} over a short length d{here.tex}, the adhesive hands {onto('it', 'them')}, and {said['load_in']} {into('loses', 'lose')}.",
         "latex": [rf"\frac{{d{fo}}}{{d{here.tex}}} = {ta}, \qquad \frac{{d{fi}}}{{d{here.tex}}} = -{ta}", rf"{fi} + {fo} = {total.latex()}"]},
        {"title": "The adhesive's shear", "text": f"The adhesive shears by the difference of the two adherends' {moves}{', and each adherend shears through its thickness with it' if crossed else ''}.",
         "latex": [rf"{ta} = {k_tex}\left({uo} - {ui}\right)" + (rf", \qquad {k_tex} = {k.latex()}" if crossed else "")]},
        {"title": "Each adherend's stretch", "text": f"Each adherend {stretch} by the load it carries{' and by the change of temperature' if heated else ''}.",
         "latex": [rf"\frac{{d{uo}}}{{d{here.tex}}} = {Div(force['load_out'], s_out).latex()}{given_extra['load_out']}, \qquad \frac{{d{ui}}}{{d{here.tex}}} = {Div(force['load_in'], s_in).latex()}{given_extra['load_in']}"]},
    ]
    right = steady.latex() if steady.tex in extra else long_bond.latex() if ends != "anchor" else None
    governing = rf"\frac{{d^2{fo}}}{{d{here.tex}^2}} = {lam_is.tex}^2 {fo}" if right is None else rf"\frac{{d^2{fo}}}{{d{here.tex}^2}} = {lam_is.tex}^2\left({fo} - {right}\right)"
    lam_tex = rf"{lam_is.tex}^2 = {squared.latex()}"
    steps.append({"title": "The governing equation", "text": f"Differentiating the adhesive's shear stress and putting in the two before it leaves one equation for the load {said['load_out']} {onto('carries', 'carry')}.",
                  "latex": [governing, lam_tex, *(rf"{name} = {ex.latex()}" for name, ex in extra.items())]})
    steps.append({"title": "The ends", "text": said_ends, "latex": [r", \qquad ".join(rf"{f.latex()} = {v.latex()} \ \text{{at}}\ {place}" for place, f, v in conditions)]})
    steps.append({"title": "The solution", "text": "The solution is a sum of a hyperbolic cosine and a hyperbolic sine, and the two ends set how much of each. The shear stress is its slope.",
                  "latex": [rf"{fo}({here.tex}) = {out.latex()}", rf"{ta}({here.tex}) = \frac{{d{fo}}}{{d{here.tex}}} = {tau.latex()}"]})
    # of a joint with an adherend on each face the loads are one bond's: half of the middle one's, and the one on that face's
    carrying = {side: said[side] if not middle else f"half of {said[side]}" if side == middle else f"{said[side]}, on one face" for side in part}
    peak_tex = rf"\left|{ta}\right|_{{\max}} = {largest.latex()}"
    results = [
        {"label": f"Load in {carrying['load_out']}", "latex": [rf"{fo}({here.tex}) = {out.latex()}"]},
        {"label": f"Load in {carrying['load_in']}", "latex": [rf"{fi}({here.tex}) = {inn.latex()}"]},
        {"label": "Shear stress in the adhesive", "latex": [rf"{ta}({here.tex}) = {tau.latex()}"]},
        {"label": "At the bond's ends", "latex": [rf"{ta} = {ex.latex()} \ \text{{at}}\ {place}" for place, ex in at.items()]},
        *([] if ends == "lap" and not balanced else [{"label": "Largest, in size", "latex": [peak_tex]}]),
        {"label": "With", "latex": [lam_tex, *([rf"{k_tex} = {k.latex()}"] if crossed else []), *(rf"{name} = {ex.latex()}" for name, ex in extra.items())]},
    ]
    kept = [(key, symbol(value), False) for key, value in stated.items()] + [(key, symbol(value), True) for key, value in ours.items()]
    given: list[dict] = []
    for key, sym, mine in kept:  # one letter that is both adherends' is said once
        kind = key.partition(".")[2]
        shared = kind in ("modulus", "thickness", "expansion", "transverse_modulus") and sum(k.partition(".")[2] == kind and s == sym for k, s, _ in kept) > 1
        row = {"latex": sym.latex(), "what": _what(key, said, loading, shared or same.get(kind, False), middle), "ours": mine}
        if all(row["latex"] != other["latex"] for other in given):
            given.append(row)
    given += [{"latex": force[side].latex(), "what": f"the load in {carrying[side]}, per unit width", "ours": True} for side in ("load_out", "load_in") if side in ours_for]
    trees = {"load_in": inn, "load_out": out, "shear": tau, "peak": largest, "lambda_squared": squared, "ends": at, "extra": extra | ({k_tex: k} if crossed else {}), "force": force["load_out"]}
    notes = [f"The load and {said[middle]} are the whole joint's: each bond takes half of both, and the loads above are one bond's."] if middle else []
    where = "its middle" if origin == "middle" else "its start"
    notes.append(f"${here.tex}$ is measured along the bond from {where}. A positive shear stress hands load from {said['load_in']} to {said['load_out']}; with the other sign convention every shear stress changes its sign.")
    return {"lead": lead, "peak": f"The largest shear stress is {peak_at}.", "why": why, "results": results, "steps": steps, "given": given, "notes": notes, "assumed": ASSUMED,
            # the letters of the free-body diagram the balance of a short length is read from (ADR-0238 amendment 4)
            "free_body": {"load_out": {"name": _capital(said["load_out"]), "load": fo}, "load_in": {"name": _capital(said["load_in"]), "load": fi}, "shear": ta, "along": here.tex},
            "ends": ends, "said": {key: _what(key, said, loading, False, middle) for key in stated}, "trees": trees}


def adherend_shear_effect(table: dict) -> dict | None:
    """What the adherends' shear through their thickness does to the adhesive's largest shear stress in a long bond (amendment 41), for a joint's table
    that need not be whole. There the largest stress is the load times λ times a share the moduli set, so the ratio of the two, with that shear and
    without it, is the ratio of the two λ (`step_constants`), and each adherend's modulus, the load and the length leave it. It needs one step's two
    thicknesses, both transverse shear moduli, and one adhesive's thickness and shear modulus: None where one is not stated, or the steps are several.
    The answer is a formula's as `joint_formula` gives it, with the values stated in it, and `method`, `from` and `ratio`."""
    steps, glues, sides = table.get("steps") or [], table.get("adhesives") or [], table.get("adherends") or {}
    if len(steps) != 1 or len(glues) != 1:
        return None
    key, step, glue = "transverse_shear_modulus", steps[0], glues[0]
    thick = {side: step.get(f"{side}_thickness") for side in MIDDLES}
    through = {side: step.get(f"{side}_{key}", (sides.get(side) or {}).get(key)) for side in MIDDLES}
    if None in (*thick.values(), *through.values(), glue.get("shear_modulus"), glue.get("thickness")):
        return None
    system, middle = UNIT_SYSTEMS[table["units"]], table.get("middle") if table.get("middle") in MIDDLES else None
    metres = {side: value * system["length"][0] * (0.5 if side == middle else 1.0) for side, value in thick.items()}  # one bond's: half the middle one
    pascals = {side: value * system["modulus"][0] for side, value in through.items()}
    lap = [Step(1.0, metres["load_out"], 1.0, metres["load_in"], 1.0)]  # the ratio is the same for every length and every modulus along the load
    bond = Adhesive(glue["shear_modulus"] * system["stress"][0], glue["thickness"] * system["length"][0], 1.0)

    def ratio(share: float) -> float:
        return step_constants(with_adherend_shear(lap, [pascals["load_out"]], [pascals["load_in"]], share)[0], bond, 1.0)[0] / step_constants(lap[0], bond, 1.0)[0]

    own = (table.get("transverse") or {}).get("share", ADHEREND_SHARE)
    other = ADHEREND_SHARE if abs(own - ADHEREND_SHARE) > 1e-3 else OTHER_SHARE  # as the solver's own answer gives it
    parts = {ADHEREND_SHARE: "a third", OTHER_SHARE: "a quarter", 0.5: "half"}
    part = lambda share: next((word for at, word in parts.items() if abs(share - at) < 1e-3), f"{share:.4g}")  # noqa: E731
    falls = ratio(own)
    usual = {side: f"the {side.replace('_', '-')} adherend" if not middle else "the middle adherend" if side == middle else "each outer adherend" for side in MIDDLES}
    names = {side: str((sides.get(side) or {}).get("name") or usual[side]) for side in MIDDLES}
    unit = {kind: system[kind][1] for kind in ("length", "modulus", "stress")}
    value = lambda amount, kind: f"{amount:.6g} {unit[kind]}"  # noqa: E731
    letters = {"load_in": ("t_i", "G_i"), "load_out": ("t_o", "G_o")}
    terms = " + ".join(rf"\frac{{{letters[side][0]}{'/2' if side == middle else ''}}}{{{letters[side][1]}}}" for side in MIDDLES)
    in_tex = lambda share: Num(Fraction(share).limit_denominator(12)).latex() if abs(float(Fraction(share).limit_denominator(12)) - share) < 1e-4 else f"{share:.4g}"  # noqa: E731
    under = lambda share: rf"\frac{{1}}{{\sqrt{{1 + {in_tex(share)}\,\frac{{G_a}}{{t_a}}\left({terms}\right)}}}}"  # noqa: E731
    given = [row for side in MIDDLES for row in (
        {"latex": letters[side][0], "what": f"{_whose(names[side])} {'whole ' if side == middle else ''}thickness, {value(thick[side], 'length')}", "ours": True},
        {"latex": letters[side][1], "what": f"{_whose(names[side])} transverse shear modulus, {value(through[side], 'modulus')}", "ours": True})]
    given += [{"latex": "t_a", "what": f"the adhesive's thickness, {value(glue['thickness'], 'length')}", "ours": True},
              {"latex": "G_a", "what": f"the adhesive's shear modulus, {value(glue['shear_modulus'], 'stress')}", "ours": True}]
    lowers = lambda at: f"a factor of {1 / at:.4g}, or {100 * (1 - at):.3g} % lower"  # noqa: E731
    both = r"\frac{\tau_{\max,\,\text{with}}}{\tau_{\max,\,\text{without}}} = \frac{\lambda_{\text{with}}}{\lambda_{\text{without}}}"
    return {
        "lead": f"The largest shear stress falls to {falls:.4g} of what it is without the adherends' shear: {lowers(falls)}",
        "why": f"The adherends' shear acts as more thickness in the bond, so the load goes over in a longer stretch of it and its peak is lower. This takes {part(own)} of each thickness to shear with the bond; "
               f"with {part(other)}, as some texts take, it falls to {ratio(other):.4g}: {lowers(ratio(other))}.",
        "peak": "This is of a bond long beside $1/\\lambda$, five times it or more. There the ratio is the same whatever the load, the length and each adherend's own modulus are, so none of them is asked for. A shorter bond gains less.",
        "results": [{"label": f"With {part(share)} of each thickness", "latex": [rf"{both} = {under(share)} = {ratio(share):.4g}"]} for share in (own, other)],
        "steps": [{"title": "The largest stress of a long bond", "text": "At the bond's end the largest shear stress is the load times λ, times a share the two adherends' stiffnesses set.", "latex": [r"\tau_{\max} \propto N_x\,\lambda"]},
                  {"title": "What that shear changes", "text": "Each adherend's shear through its thickness is in series with the adhesive's, and it is in λ alone.",
                   "latex": [rf"\lambda^2 = k\left(\frac{{1}}{{E_o t_o}} + \frac{{1}}{{E_i t_i}}\right), \qquad \frac{{1}}{{k_{{\text{{without}}}}}} = \frac{{t_a}}{{G_a}}, \qquad \frac{{1}}{{k_{{\text{{with}}}}}} = \frac{{t_a}}{{G_a}} + {in_tex(own)}\left({terms}\right)"]},
                  {"title": "The ratio", "text": "The stiffnesses and the load are the same in both, and leave the ratio.", "latex": [rf"{both} = {under(own)}"]}],
        "given": given, "notes": ["The middle adherend has a bond on each face, so half of its thickness goes with each."] if middle else [],
        "assumed": ASSUMED + " The bond is long beside the distance the load takes to pass over.",
        "ends": "doubler" if table.get("doubler") else "lap", "method": "Hand calculation · linear elastic · of a long bond, from the values stated",
        "from": "the thicknesses and the shear moduli stated", "ratio": falls}


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def _stiffer(part: dict[str, dict[str, Sym]], one_e: bool, one_t: bool) -> tuple[str, str]:
    """The two sides of the comparison that says at which end a lap's stress is larger, what is common to both taken out, in plain letters."""
    pick = (lambda p: (p["thickness"],)) if one_e else (lambda p: (p["modulus"],)) if one_t else (lambda p: (p["modulus"], p["thickness"]))
    return tuple(r"\,".join(sym.latex() for sym in pick(part[side])) for side in ("load_out", "load_in"))  # type: ignore[return-value]


def _what(key: str, said: dict[str, str], loading: str, both: bool, middle: str | None) -> str:
    """What a letter is, in the joint's own names."""
    side, _, kind = key.partition(".")
    if side in said:
        whose = "each adherend's" if both else _whose(said[side])
        what = {"modulus": "in-plane shear modulus" if loading == "shear" else "modulus", "thickness": "thickness", "expansion": "coefficient of thermal expansion",
                "transverse_modulus": "transverse shear modulus", "force": "load, per unit width"}[kind]
        return f"{whose} {'whole ' if kind == 'thickness' and side == middle else ''}{what}"
    if key == "load":
        return f"the {'in-plane shear ' if loading == 'shear' else ''}load on the {'whole joint' if middle else 'joint'}, per unit width"
    return SYMBOLS[key]
