"""The cited material library as engine inputs (ADR-0020).

The website records every material value with its source, page and printed unit in
`lib/curated-materials.ts`. `scripts/export-material-library.ts` writes those records to
`data/material-library.json` inside this package, and this module turns one dataset into a
`Lamina` in SI units with the citation of every value it used. The conversion happens here
and nowhere else (ADR-0002). Nothing is defaulted: a dataset that lacks an elastic input set,
a Poisson ratio or a value the caller needs raises an error that names what is missing
(ADR-0003).

Which recorded key supplies which engine quantity:

- E1, E2, G12, nu12: the dataset's own `elasticInputs` map (tensile moduli and the tensile
  Poisson ratio for test reports; the single moduli of textbook tables).
- Strengths, all five or none: F1t, or the cross-ply back-out F1t-derived when the report gives no
  direct value (ADR-0229 amendment 1); F1c, or the cross-ply back-out F1c-derived when no direct
  value exists; F2t; F2c; F6 from F12 (a V-notched beam or textbook shear strength) or from
  F12-5pct (ASTM D3518 at 5% strain), or from F12-max (ASTM D3518's maximum when the specimen failed before 5% strain; the
  same quantity of that test, ADR-0229). The 0.2% offset shear strength is never used as F6.
- Thermal expansion, both or none: alpha1 and alpha2.
- Ply thickness: tply, or tply-WT for the woven glass record.
- Density and fiber volume fraction, each when the record states one value: density, density-LT,
  density-WT or density-nominal; Vf, Vf-LT, Vf-WT or Vf-nominal (a percentage there, a fraction here).
  No analysis uses them, so they sit in `extra_values`, apart from `values`: a deck header lists only
  what the model used, and stays as it was.
"""

import json
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files

from .lamina import Lamina, Strengths, ThermalExpansion
from .units import DEG_F, FOOT, INCH, POUND_MASS, PSI

LIBRARY_FILE = "data/material-library.json"

# Printed unit -> (factor to SI, SI unit). A value times the factor is the SI value.
_TO_SI = {
    "Pa": (1.0, "Pa"), "MPa": (1e6, "Pa"), "GPa": (1e9, "Pa"),
    "psi": (PSI, "Pa"), "ksi": (1e3 * PSI, "Pa"), "Msi": (1e6 * PSI, "Pa"),
    "—": (1.0, "—"),
    "m": (1.0, "m"), "mm": (1e-3, "m"), "in": (INCH, "m"),
    "10⁻⁶/K": (1e-6, "1/K"), "10⁻⁶/°C": (1e-6, "1/K"), "10⁻⁶/°F": (1e-6 / DEG_F, "1/K"),
    "kg/m³": (1.0, "kg/m³"), "g/cm³": (1e3, "kg/m³"), "lb/ft³": (POUND_MASS / FOOT**3, "kg/m³"),
    "%": (1e-2, "—"),
}
_MODULUS_UNITS = {"Pa", "MPa", "GPa", "psi", "ksi", "Msi"}
_STRENGTH_KEYS = {"F1t": ("F1t", "F1t-derived"), "F1c": ("F1c", "F1c-derived"), "F2t": ("F2t",), "F2c": ("F2c",),
                  "F6": ("F12", "F12-5pct", "F12-max")}
_ALPHA_KEYS = {"alpha1": ("alpha1",), "alpha2": ("alpha2",)}
_THICKNESS_KEYS = ("tply", "tply-WT")
_DENSITY_KEYS = ("density", "density-LT", "density-WT", "density-nominal")
_DENSITY_UNITS = {"kg/m³", "g/cm³", "lb/ft³"}
_VF_KEYS = ("Vf", "Vf-LT", "Vf-WT", "Vf-nominal")


@dataclass(frozen=True)
class CitedValue:
    """One library value the engine used, in SI and as printed, with its page."""

    role: str  # the engine quantity: E1, E2, G12, nu12, F1t, F1c, F2t, F2c, F6, alpha1, alpha2, tply
    key: str  # the library property key it came from
    value: float  # SI
    unit: str  # SI unit
    source_value: float
    source_unit: str
    basis: str
    page: int
    printed_page: int | None
    reference_url: str


@dataclass(frozen=True)
class LibraryMaterial:
    """A library dataset resolved to engine inputs, with the citation of every value used."""

    material_id: str
    name: str
    dataset_id: str
    dataset: str
    record_revision: str | None
    rights: str
    citation: str
    lamina: Lamina
    ply_thickness_m: float | None
    values: tuple[CitedValue, ...]
    not_provided: tuple[str, ...]  # what this dataset cannot supply, and why
    authors: str | None = None  # the source's authors when the record names them; not part of `citation`, so deck headers stay as they were
    density_kg_per_m3: float | None = None  # the composite density the record states, for the areal mass of a stack
    fiber_volume_fraction: float | None = None  # a fraction, from the record's percentage
    extra_values: tuple[CitedValue, ...] = ()  # density and Vf with their pages; stated by the record, used by no analysis
    architecture: str | None = None  # the record's own words for the reinforcement: "Unidirectional ...", "Woven ...", a core's

    @property
    def woven(self) -> bool:
        """Whether the record is a woven fabric, its fibres running both ways in the ply (ADR-0197)."""
        return (self.architecture or "").strip().lower().startswith("woven")

    def value(self, role: str) -> CitedValue:
        """A cited value by its role: one the analysis used, or one the record states beside them."""
        for item in self.values + self.extra_values:
            if item.role == role:
                return item
        raise KeyError(role)


@lru_cache(maxsize=1)
def load_library() -> dict:
    """The exported library, read once from the package data file."""
    data = json.loads((files("anisotropy_engine") / LIBRARY_FILE).read_text(encoding="utf-8"))
    if data.get("schemaVersion") != 1 or not isinstance(data.get("datasets"), list):
        raise ValueError("material-library.json is not a schema version 1 library export")
    return data


def list_datasets() -> list[dict]:
    """Every dataset: material id and name, dataset id and label, the test environment its source measured it in (ADR-0229), whether
    it has elastic inputs."""
    return [{"material_id": d["materialId"], "name": d["name"], "dataset_id": d["datasetId"],
             "dataset": d["dataset"], "primary": d["primary"], "strength_basis": d.get("strengthBasis"), "rights": d["source"]["rights"],
             "environment": d.get("environment"), "elastic_inputs": d["elasticInputs"] is not None}
            for d in load_library()["datasets"]]


def find_dataset(material_id: str, dataset_id: str | None = None) -> dict:
    """The dataset record for a material: its primary dataset, or the named one."""
    datasets = [d for d in load_library()["datasets"] if d["materialId"] == material_id]
    if not datasets:
        known = sorted({d["materialId"] for d in load_library()["datasets"]})
        raise ValueError(f"unknown library material {material_id!r}; known materials: {known}")
    if dataset_id is None:
        return next(d for d in datasets if d["primary"])
    for d in datasets:
        if d["datasetId"] == dataset_id:
            return d
    raise ValueError(f"material {material_id!r} has no dataset {dataset_id!r}; "
                     f"its datasets are {[d['datasetId'] for d in datasets]}")


def strength_dataset(material_id: str, basis: str) -> str:
    """The id of a material's dataset of design strengths at a basis ("B-basis"), kept beside its means (ADR-0126); refused by name
    when the library holds none for that material."""
    find_dataset(material_id)  # an unknown material is refused with the known ones
    found = [d["datasetId"] for d in load_library()["datasets"] if d["materialId"] == material_id and d.get("strengthBasis") == basis]
    if not found:
        held = sorted({d["materialId"] for d in load_library()["datasets"] if d.get("strengthBasis") == basis})
        raise ValueError(f"the library holds no {basis} strengths for {material_id!r}; materials with them: {held}")
    return found[0]


def _si(prop: dict, allowed_units: set[str] | None = None) -> tuple[float, str]:
    if "valueEnd" in prop or "valueQualifier" in prop:
        raise ValueError(f"{prop['key']} is a range or a bound, not a single value")
    unit = prop["unit"]
    if unit not in _TO_SI or (allowed_units is not None and unit not in allowed_units):
        raise ValueError(f"{prop['key']} has unit {unit!r}, which the loader cannot convert here")
    factor, si_unit = _TO_SI[unit]
    return float(prop["value"]) * factor, si_unit


def _cite(role: str, prop: dict, dataset: dict, allowed_units: set[str] | None = None) -> CitedValue:
    value, unit = _si(prop, allowed_units)
    source = dataset["source"]
    # A book's link opens its publisher's page and a search link opens a search: neither is the document, so the value
    # links there as it is and is cited by its printed page (ADR-0018 amendment 2). Every other link opens the document
    # itself, at the value's page.
    linked_document = source.get("kind") != "book" and source.get("linkKind") != "search"
    anchor = f"#page={prop['sourcePage']}" if linked_document else ""
    reference = source["url"]
    return CitedValue(role=role, key=prop["key"], value=value, unit=unit,
                      source_value=float(prop.get("sourceValue", prop["value"])),
                      source_unit=prop.get("sourceUnit", prop["unit"]), basis=prop["basis"],
                      page=int(prop["sourcePage"]), printed_page=prop.get("printedPage"),
                      reference_url=f"{reference}{anchor}")


def _first(props: dict[str, dict], keys: tuple[str, ...]) -> dict | None:
    return next((props[key] for key in keys if key in props), None)


def library_material(material_id: str, dataset_id: str | None = None) -> LibraryMaterial:
    """Resolve a library dataset to a `Lamina` in SI with the citation of every value used.

    Raises ValueError for an unknown material or dataset, or a dataset without an elastic
    input set. Strengths and thermal expansion are attached only when the dataset supplies a
    complete set; otherwise `not_provided` says what is missing.
    """
    d = find_dataset(material_id, dataset_id)
    props = {p["key"]: p for p in d["properties"]}
    inputs = d["elasticInputs"]
    if not inputs:
        raise ValueError(f"dataset {d['datasetId']!r} of {material_id!r} has no elastic input set: {d['application']}")
    cited = [_cite(role, props[inputs[role]], d, _MODULUS_UNITS if role != "nu12" else {"—"})
             for role in ("E1", "E2", "G12", "nu12")]
    not_provided: list[str] = []

    strengths = None
    found = {role: _first(props, keys) for role, keys in _STRENGTH_KEYS.items()}
    missing = [f"{role} (none of {', '.join(keys)})" for role, keys in _STRENGTH_KEYS.items() if found[role] is None]
    if missing:
        not_provided.append("strengths: missing " + "; ".join(missing))
    else:
        strength_values = [_cite(role, prop, d, _MODULUS_UNITS) for role, prop in found.items()]
        cited.extend(strength_values)
        strengths = Strengths(**{v.role: v.value for v in strength_values})

    expansion = None
    alphas = {role: _first(props, keys) for role, keys in _ALPHA_KEYS.items()}
    if all(alphas.values()):
        alpha_values = [_cite(role, prop, d, {"10⁻⁶/K", "10⁻⁶/°C", "10⁻⁶/°F"}) for role, prop in alphas.items()]
        cited.extend(alpha_values)
        expansion = ThermalExpansion(**{v.role: v.value for v in alpha_values})
    else:
        not_provided.append("thermal expansion: no alpha1 and alpha2")

    thickness = _first(props, _THICKNESS_KEYS)
    ply_thickness_m = None
    if thickness is None:
        not_provided.append("ply thickness: no tply")
    else:
        t = _cite("tply", thickness, d, {"m", "mm", "in"})
        cited.append(t)
        ply_thickness_m = t.value

    extras: dict[str, float | None] = {"density": None, "Vf": None}
    extra_values: list[CitedValue] = []
    for role, keys, units, label in (("density", _DENSITY_KEYS, _DENSITY_UNITS, "density"),
                                     ("Vf", _VF_KEYS, {"%"}, "fiber volume fraction")):
        prop = _first(props, keys)
        if prop is None:
            not_provided.append(f"{label}: none of {', '.join(keys)}")
            continue
        try:
            value = _cite(role, prop, d, units)
        except ValueError as error:  # a range, a bound or a unit the loader does not convert: left out, never guessed
            not_provided.append(f"{label}: {error}")
            continue
        extra_values.append(value)
        extras[role] = value.value

    lamina = Lamina(E1=cited[0].value, E2=cited[1].value, G12=cited[2].value, nu12=cited[3].value,
                    strengths=strengths, thermal_expansion=expansion)
    source = d["source"]
    citation = f"{source['title']} · {source['revision']} · {source['publisher']}" + (f" · {source['date']}" if source["date"] else "")
    return LibraryMaterial(material_id=d["materialId"], name=d["name"], dataset_id=d["datasetId"], dataset=d["dataset"],
                           record_revision=d["recordRevision"], rights=source["rights"], citation=citation,
                           lamina=lamina, ply_thickness_m=ply_thickness_m, values=tuple(cited),
                           not_provided=tuple(not_provided), authors=source.get("authors"),
                           density_kg_per_m3=extras["density"], fiber_volume_fraction=extras["Vf"], extra_values=tuple(extra_values),
                           architecture=d.get("architecture"))


def partial_strengths(material_id: str, dataset_id: str | None = None) -> tuple[dict[str, CitedValue], dict[str, list[dict]]]:
    """The strengths a dataset gives when it does not give all five: each one found, cited as `library_material` cites it, and for each
    one missing the values the dataset reports near it under another definition (a shear strength at 0.2 % offset for F6), each as
    {"label", "value", "unit"} in the source's own words and units. A dataset with all five, or none, gives two empty answers: the
    first is `library_material`'s to make a ply of, the second has nothing to carry."""
    d = find_dataset(material_id, dataset_id)
    props = {p["key"]: p for p in d["properties"]}
    found = {role: _first(props, keys) for role, keys in _STRENGTH_KEYS.items()}
    held = {role: _cite(role, prop, d, _MODULUS_UNITS) for role, prop in found.items() if prop is not None}
    if not held or len(held) == len(_STRENGTH_KEYS):
        return {}, {}
    near = {role: [{"label": p["label"], "value": float(p.get("sourceValue", p["value"])), "unit": p.get("sourceUnit", p["unit"])}
                   for key, p in props.items() if key.startswith(f"{keys[0]}-") and "valueEnd" not in p and "valueQualifier" not in p]
            for role, keys in _STRENGTH_KEYS.items() if found[role] is None}
    return held, near


_ADHESIVE_FAMILY = "Structural adhesive"
# An adhesive's strength is its ultimate shear stress where the source gives one, else the apparent one of a lap test (ADR-0230).
_ADHESIVE_KEYS = {"shear_modulus": ("G-adhesive",), "shear_strength": ("tau-ultimate", "tau-apparent"), "thickness": ("bondline",)}


@dataclass(frozen=True)
class LibraryAdhesive:
    """A structural adhesive of the library (ADR-0230, ADR-0240): the values a bond is worked with, each with its citation. They are what a published
    test reported, typical and never a design value; a value its source does not give is not here."""

    material_id: str
    name: str
    form: str  # "Film adhesive" or "Paste adhesive"
    dataset_id: str
    citation: str
    conditions: str
    values: tuple[CitedValue, ...]

    def value(self, role: str) -> CitedValue | None:
        return next((item for item in self.values if item.role == role), None)


def library_adhesive(material_id: str, dataset_id: str | None = None) -> LibraryAdhesive:
    """An adhesive of the library at its record's condition: shear modulus, shear strength and the tested bond line, in SI, as far as its source gives them."""
    d = find_dataset(material_id, dataset_id)
    if d.get("family") != _ADHESIVE_FAMILY:
        raise ValueError(f"{material_id!r} is not an adhesive in the library (its family is {d.get('family')!r})")
    props = {p["key"]: p for p in d["properties"]}
    found = {role: _first(props, keys) for role, keys in _ADHESIVE_KEYS.items()}
    values = tuple(_cite(role, prop, d, {"m", "mm", "in"} if role == "thickness" else _MODULUS_UNITS) for role, prop in found.items() if prop is not None)
    return LibraryAdhesive(material_id=d["materialId"], name=d["name"], form=d["architecture"], dataset_id=d["datasetId"], citation=cited(d["source"]),
                           conditions=d["conditions"], values=values)


def cited(source: dict) -> str:
    """A source as an answer names it: who wrote it, its title, its number and its year."""
    return ", ".join(part for part in (source.get("authors"), source["title"], source["revision"], source["date"] and source["date"][:4]) if part)


def list_adhesives() -> list[dict]:
    """The library's structural adhesives by id and name, film or paste, each once: what may be chosen where typical values are asked for."""
    return [{"id": d["materialId"], "name": d["name"], "form": d["architecture"]} for d in load_library()["datasets"]
            if d["primary"] and d.get("family") == _ADHESIVE_FAMILY]


def list_plies() -> list[dict]:
    """The library's plies that can be worked with, by id and name, with their family and how their fibres run."""
    return [{"id": d["materialId"], "name": d["name"], "family": d["family"], "fibres": d["architecture"]} for d in load_library()["datasets"]
            if d["primary"] and d["elasticInputs"]]


_CORE_FAMILY = "Sandwich cores"
_CORE_KEYS = {"modulus": ("compression-modulus-nominal",), "shear_modulus": ("shear-modulus-nominal",),
              "shear_strength": ("shear-strength-nominal",), "density": ("density",)}


@dataclass(frozen=True)
class LibraryCore:
    """A library sandwich core resolved to the values a model of it needs, each with its citation (ADR-0117).

    Only a core whose record gives one shear modulus is read: a honeycomb's two ribbon directions are not modeled yet."""

    material_id: str
    name: str
    dataset_id: str
    citation: str
    rights: str
    modulus_Pa: float  # through the thickness, in compression, nominal
    shear_modulus_Pa: float  # nominal
    shear_strength_Pa: float | None  # nominal
    density_kg_m3: float
    values: tuple[CitedValue, ...]


def library_core(material_id: str, dataset_id: str | None = None) -> LibraryCore:
    """A sandwich core from the library: its nominal compression and shear moduli, shear strength and density, in SI."""
    d = find_dataset(material_id, dataset_id)
    if d.get("family") != _CORE_FAMILY:
        raise ValueError(f"{material_id!r} is not a sandwich core in the library (its family is {d.get('family')!r})")
    props = {p["key"]: p for p in d["properties"]}
    found = {role: _first(props, keys) for role, keys in _CORE_KEYS.items()}
    missing = [role for role in ("modulus", "shear_modulus", "density") if found[role] is None]
    if missing:
        raise ValueError(f"the library record of {material_id!r} gives no single {', '.join(missing)}: "
                         "only a core with one compression modulus and one shear modulus is read")
    cited = {role: _cite(role, prop, d, _DENSITY_UNITS if role == "density" else _MODULUS_UNITS)
             for role, prop in found.items() if prop is not None}
    source = d["source"]
    citation = f"{source['title']} · {source['revision']} · {source['publisher']}" + (f" · {source['date']}" if source["date"] else "")
    return LibraryCore(material_id=d["materialId"], name=d["name"], dataset_id=d["datasetId"], citation=citation, rights=source["rights"],
                       modulus_Pa=cited["modulus"].value, shear_modulus_Pa=cited["shear_modulus"].value,
                       shear_strength_Pa=cited["shear_strength"].value if "shear_strength" in cited else None,
                       density_kg_m3=cited["density"].value, values=tuple(cited.values()))
