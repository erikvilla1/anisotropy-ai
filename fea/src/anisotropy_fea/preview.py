"""What the studio draws before a coupon is solved (ADR-0051): the mesh, its named sets, what is held and what is loaded, the plies,
the material and the probes, as one JSON-ready dict in the spec's units.

Everything here is read from the model `femodel.build_model` made; nothing is computed beyond unit conversion and counting. The
browser draws it and never changes it: a change goes back through the values file and the checks.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .femodel import FEModel
from .quality import QualityField, quality_summary
from .spec import TEST_CODES, area_regions, coupon_card, edge_regions, full_angles, layup_text, spec_ply_thicknesses, uniform_ply_thickness
from .units import UNIT_LABEL, from_si

DOF_WORDS = {1: "x", 2: "y", 3: "z", 4: "rotation about x", 5: "rotation about y", 6: "rotation about z"}


def _coupled_set(model: FEModel, target: str) -> tuple[str, str | None]:
    """The coupon node set a boundary or load acts on, and the reference point it acts through, if any."""
    for coupling in model.couplings:
        if coupling.reference_set == target:
            return coupling.node_set, target
    return target, None


def preview_data(model: FEModel, quality: QualityField | None = None) -> dict[str, Any]:
    spec, mesh, units = model.spec, model.mesh, model.spec.units
    length = lambda v: from_si(float(v), "length", units)  # noqa: E731
    stress = lambda v: None if v is None else from_si(float(v), "stress", units)  # noqa: E731
    g, loading, material = spec.geometry, spec.loading, model.material
    corners = mesh.corners
    thickness_m = sum(ply.thickness_m for ply in model.section.plies)
    sets = model.node_sets
    held = []
    for boundary in model.boundaries:
        if boundary.value != 0.0:
            continue  # the moving grip's prescribed value is the loading, listed below
        if boundary.target not in sets and _coupled_set(model, boundary.target)[1] is None:
            continue  # a single node named Instance.label
        node_set, through = _coupled_set(model, boundary.target)
        held.append({"set": node_set, "through": through, "dofs": list(range(boundary.dof_first, boundary.dof_last + 1)),
                     "directions": [DOF_WORDS[d] for d in range(boundary.dof_first, boundary.dof_last + 1)], "nodes": int(sets[node_set].size)})
    loads: list[dict[str, Any]] = []  # every load of a plate, each shaped as the single `loaded` entry below (ADR-0054)
    if model.plate:
        for ld in spec.loads:
            if ld.pressure is not None:
                nodes = np.unique(mesh.corners[model.element_sets[ld.region]]).tolist()
                loads.append({"set": ld.region, "through": None, "control": "pressure", "dof": 3, "direction": ("-" if ld.pressure > 0 else "+") + "z",
                              "value": from_si(ld.pressure, "stress", units), "unit": UNIT_LABEL[units]["stress"], "nodes": len(nodes),
                              **({"distribution": ld.distribution} if ld.distribution != "uniform" else {})})
            else:
                count = int(sets[ld.region].size) if ld.region in sets else int(np.unique(mesh.corners[model.element_sets[ld.region]]).size)
                value = from_si(ld.total, "force", units)
                loads.append({"set": ld.region, "through": None, "control": "force", "dof": ld.dof, "direction": ("+" if value >= 0 else "-") + DOF_WORDS[ld.dof],
                              "value": value, "unit": UNIT_LABEL[units]["force"], "nodes": count})
        for s in spec.supports:
            if s.value:
                dof = s.dofs[0]
                value = length(s.value) if dof <= 3 else s.value
                loads.append({"set": s.region, "through": None, "control": "displacement", "dof": dof, "direction": ("+" if value >= 0 else "-") + DOF_WORDS[dof],
                              "value": value, "unit": UNIT_LABEL[units]["length"] if dof <= 3 else "rad", "nodes": int(sets[s.region].size)})
        loaded = loads[0]
    elif model.nose_sets:  # a bending coupon: each loading nose its own entry, pushed by a set travel or by the share of the force its nodes carry
        for name in model.nose_sets:
            if loading.control == "displacement":
                moving = next(b for b in model.boundaries if b.target == name and b.value != 0.0)
                value, unit, dof = length(moving.value), UNIT_LABEL[units]["length"], moving.dof_first
            else:  # the force sits on the nose's nodes one by one (femodel.consistent_edge_loads), so its share is their sum
                labels = {f"{model.instance}.{int(node) + 1}" for node in sets[name]}
                on = [load for load in model.loads if load.target in labels]
                value, unit, dof = from_si(sum(load.value for load in on), "force", units), UNIT_LABEL[units]["force"], on[0].dof
            loads.append({"set": name, "through": None, "control": loading.control, "dof": dof, "direction": ("+" if value >= 0 else "-") + DOF_WORDS[dof],
                          "value": value, "unit": unit, "nodes": int(sets[name].size)})
        loaded = loads[0]
    elif loading.control == "displacement":
        moving = next(b for b in model.boundaries if b.value != 0.0)
        node_set, through = _coupled_set(model, moving.target)
        value, unit = length(moving.value), UNIT_LABEL[units]["length"]
        dof = moving.dof_first
        loaded = {"set": node_set, "through": through, "control": loading.control, "dof": dof, "direction": ("+" if value >= 0 else "-") + DOF_WORDS[dof],
                  "value": value, "unit": unit, "nodes": int(sets[node_set].size)}
    else:
        targets = {load.target for load in model.loads}
        through = next((t for t in targets if any(c.reference_set == t for c in model.couplings)), None)
        node_set = _coupled_set(model, through)[0] if through else "Grip-Top"
        value, unit = from_si(sum(load.value for load in model.loads), "force", units), UNIT_LABEL[units]["force"]
        dof = next(iter(model.loads)).dof
        loaded = {"set": node_set, "through": through, "control": loading.control, "dof": dof, "direction": ("+" if value >= 0 else "-") + DOF_WORDS[dof],
                  "value": value, "unit": unit, "nodes": int(sets[node_set].size)}
    if not loads:
        loads = [loaded]
    z = -thickness_m / 2
    plies = []
    for k, ply in enumerate(model.section.plies, start=1):
        plies.append({"index": k, "angle": ply.angle_deg, "thickness": length(ply.thickness_m), "z_bottom": length(z), "z_top": length(z + ply.thickness_m),
                      "material": ply.material})
        z += ply.thickness_m
    strengths = None if material.strengths is None else {role: stress(getattr(material.strengths, role)) for role in ("F1t", "F1c", "F2t", "F2c", "F6")}
    centroids = mesh.centroids()
    probes = {"nodes": {name: {"index": int(i), "xy": [length(mesh.xy[i, 0]), length(mesh.xy[i, 1])]} for name, i in model.probe_nodes.items()},
              "elements": {name: {"index": int(e), "xy": [length(centroids[e, 0]), length(centroids[e, 1])]} for name, e in model.probe_elements.items()}}
    geometry = {"length": length(g.length), "width": length(g.width), "tab_length": length(g.tab_length or 0.0),
                "hole_diameter": None if g.hole_diameter is None else length(g.hole_diameter), "thickness": length(thickness_m)}
    for key in ("span", "overhang", "load_span"):
        value_ = getattr(g, key)
        geometry[key] = None if value_ is None else length(value_)
    data: dict[str, Any] = {
        "units": units, "labels": UNIT_LABEL[units],
        "coupon": {"designation": spec.coupon.designation if spec.coupon else None, "title": spec.title, "kind": spec.kind,
                   "test": TEST_CODES[spec.kind][1], "card": [list(row) for row in coupon_card(spec)], "layup": layup_text(spec)},
        "geometry": geometry,
        "mesh": {"nodes": [[length(x), length(y)] for x, y in mesh.xy], "quads": corners.tolist(), "node_sets": {name: idx.tolist() for name, idx in sets.items()},
                 "element_sets": {name: idx.tolist() for name, idx in model.element_sets.items()},
                 "order": mesh.order, "mesher": mesh.mesher, "node_count": mesh.node_count, "element_count": mesh.element_count},
        "held": held, "loaded": loaded, "loads": loads,
        "regions": {"edges": list(edge_regions(spec)), "areas": list(area_regions(spec))} if model.plate else None,
        "plies": plies,
        "material": {"name": material.name, "source": material.source, "rights": material.rights, "E1": stress(material.E1), "E2": stress(material.E2),
                     "G12": stress(material.G12), "nu12": material.nu12, "G13": stress(material.G13), "G23": stress(material.G23),
                     "strengths": strengths, "f12_star": material.f12_star, "criteria": list(spec.output.fpf_criteria),
                     "citation_lines": list(material.citation_lines), "ply_thickness": None if uniform_ply_thickness(spec) is None else length(uniform_ply_thickness(spec)),
                     "ply_thicknesses": [length(t) for t in spec_ply_thicknesses(spec)], "plies": len(full_angles(spec))},
        "probes": probes,
    }
    if quality is not None:
        data["quality"] = {"summary": quality_summary(quality),
                           "per_element": {name: np.round(getattr(quality, name), 6).tolist()
                                           for name in ("aspect_ratio", "min_angle_deg", "max_angle_deg", "jacobian_ratio")}}
    return data


def shape_data(model: FEModel, stood_in: tuple[str, ...]) -> dict[str, Any]:
    """What the studio draws of a plate whose supports or loads are not stated yet (ADR-0101 amendment 1): its mesh and regions, to be
    clicked, with nothing drawn for a list that was only stood in (`checks.plate_shape`). `shape` names those lists; `loaded` is None
    when no load is stated. A list the plate does state is drawn as stated."""
    data = preview_data(model)
    if "supports" in stood_in:
        data["held"] = []
        data["loads"] = [load for load in data["loads"] if load["control"] != "displacement"]
    if "loads" in stood_in:
        data["loads"] = [load for load in data["loads"] if load["control"] == "displacement"]
    data["loaded"] = data["loads"][0] if data["loads"] else None
    data["shape"] = list(stood_in)
    return data

