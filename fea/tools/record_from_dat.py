"""Turn a CalculiX run of one of our specs into a comparison record: numbers plus provenance (ADR-0030, ADR-0007), committed for a public check, kept with the coupon for a team's coupon (ADR-0042).

    uv run python tools/record_from_dat.py checks/<test>/<spec>.toml <run folder>/<spec>-ccx.dat \
        --version 2.22 --run-by "<role>" --machine "<platform and solver build>" \
        --tolerance 0.03 --floor 0.02 --element-probes centre --out checks/<test>/records/<spec>-calculix.toml

The reference deck is the one CalculiX ran (order 2, S8R); the kernel deck is the order-1 twin on the same corner nodes. Both
default to the spec's committed decks, `decks/<spec>-ccx.inp` and `decks/<spec>-abaqus.inp` (ADR-0036).
The record stores both digests, so a changed deck is noticed. The .dat itself stays out of the repository.
"""

from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

from anisotropy_fea import paths
from anisotropy_fea.calculix import parse_dat
from anisotropy_fea.compare import format_record, load_conventions, reference_quantities, sha256_of
from anisotropy_fea.femodel import build_model
from anisotropy_fea.frd import FrdError, FrdPly, frd_peaks, frd_ply_peaks, read_frd
from anisotropy_fea.spec import load_spec
from anisotropy_fea.units import deck_units_of, from_si
from anisotropy_fea.write_calculix import STIFF_NORMAL_MARK

KNOWN_DIFFERENCES = {
    "kernel": "bilinear four-node membrane element, full 2 by 2 integration, membrane only (B = 0), no transverse shear, strain at the element centroid",
    "reference": "S8R expanded to a C3D20R brick, reduced integration, three-dimensional constitutive law with E3, nu13, nu23, transverse shear, "
                 "drilling rotation removed, values averaged over the element's integration points",
}
KNOWN_DIFFERENCES_STIFF_NORMAL = {
    "kernel": KNOWN_DIFFERENCES["kernel"],
    "reference": "S8R expanded to a C3D20R brick, reduced integration, a stiff normal (E3, G13 and G23 a million times E2 and G12, nu13 = nu23 = 0) "
                 "so the normal stays straight as laminate theory assumes; its out-of-plane stresses and strains (zz, xz, yz) mean nothing and "
                 "are not compared (ADR-0030 amendment 11); drilling rotation removed, values averaged over the element's integration points",
}
KNOWN_DIFFERENCES_BENDING = {
    "kernel": "four-node MITC4 flat shell (ADR-0053), full 2 by 2 integration, first-order shear deformation with the transverse shear "
              "stiffness from the plies' equilibrium (ADR-0053 amendment 3), "
              "curvature and transverse shear at the element centroid, ply stresses on both faces of every ply from the laminate law",
    "reference": "S8R expanded to a C3D20R brick, reduced integration, three-dimensional constitutive law with E3, nu13, nu23, transverse shear, "
                 "drilling rotation removed, one brick through the thickness, so its transverse shear is not the plies' equilibrium; "
                 "each ply's face values extrapolated linearly from its two integration levels",
}


def gauge_rows(spec) -> tuple[float, float] | None:
    """The y range of the gauge section in the deck's units for a gripped coupon: between the tab lines, less a tenth of the gauge
    length at each end, where the field is uniform; None for a coupon without tabs (a plate, a bending coupon)."""
    g = spec.geometry
    if not getattr(g, "tab_length", None) or spec.kind not in ("unnotched_tension", "unnotched_compression"):
        return None
    units = deck_units_of(spec.units)
    low, high = g.tab_length, g.length - g.tab_length
    margin = 0.1 * (high - low)
    return from_si(low + margin, "length", units), from_si(high - margin, "length", units)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("spec", type=Path)
    parser.add_argument("dat", type=Path)
    parser.add_argument("--deck-reference", type=Path, default=None, help="the deck CalculiX ran; default the spec's decks/<spec>-ccx.inp")
    parser.add_argument("--deck-kernel", type=Path, default=None, help="the order-1 twin; default the spec's decks/<spec>-abaqus.inp")
    parser.add_argument("--conventions", type=Path, default=paths.CONVENTIONS)
    parser.add_argument("--version", required=True, help="CalculiX version as `ccx -v` prints it")
    parser.add_argument("--run-by", required=True)
    parser.add_argument("--machine", required=True)
    parser.add_argument("--run-date", default=dt.date.today().isoformat())
    parser.add_argument("--tolerance", type=float, required=True)
    parser.add_argument("--floor", type=float, default=0.0)
    parser.add_argument("--element-probes", nargs="*", default=None,
                        help="element probes whose strain and per-ply values are recorded; default all. Leave out probes in gradient regions "
                             "where the element types are known to differ and say so in the comparison note")
    parser.add_argument("--node-probes", nargs="*", default=None,
                        help="node probes whose displacements are recorded; default all. Same rule as --element-probes")
    parser.add_argument("--no-reactions", action="store_true",
                        help="leave the reaction totals out: a CalculiX shell node set's printed total can be incomplete (fea/checks/calculix-conventions.toml, shell_set_totals); say so in --notes")
    parser.add_argument("--notes", default="")
    parser.add_argument("--frd", type=Path, default=None, help="the run's .frd, for the [frd] block (what PrePoMax shows: nodal, global axes); default the .dat's "
                                                                "neighbour; `--frd none` leaves the block out")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.deck_reference = args.deck_reference or paths.deck_path(args.spec, "ccx")
    args.deck_kernel = args.deck_kernel or paths.deck_path(args.spec, "abaqus")

    spec = load_spec(args.spec)
    spec2 = spec.model_copy(update={"mesh": spec.mesh.model_copy(update={"element_order": 2})})
    model = build_model(spec2)
    conventions = load_conventions(args.conventions)
    if conventions["calculix_version"].split(".")[0] != args.version.split(".")[0]:
        raise SystemExit(f"conventions were detected on CalculiX {conventions['calculix_version']}; this run is {args.version}: re-run the detection first")
    stiff = STIFF_NORMAL_MARK in args.deck_reference.read_text(encoding="utf-8")  # the deck CalculiX ran says whether its normal was stiff
    dat = parse_dat(args.dat.read_text(encoding="utf-8", errors="replace"))
    expected = reference_quantities(model, dat, conventions, element_probes=args.element_probes, node_probes=args.node_probes, reactions=not args.no_reactions)
    expected = {"tolerance": args.tolerance, "floor": args.floor, **expected}
    frd = None
    frd_path = args.dat.with_suffix(".frd") if args.frd is None else (None if str(args.frd).lower() == "none" else args.frd)
    if frd_path is not None and frd_path.is_file():
        try:
            frd_file = read_frd(frd_path)
            frd = frd_peaks(frd_file, gauge_rows(spec), in_plane=stiff)
            # each ply's peaks in its own fibre axes beside the viewer's global ones (ADR-0066); the thicknesses in the file's units
            plies = [FrdPly(p.angle_deg, p.fibre_deg, from_si(p.thickness_m, "length", deck_units_of(spec.units))) for p in model.section.plies]
            frd["plies"] = frd_ply_peaks(frd_file, plies, gauge_rows(spec))
        except FrdError as exc:
            print(f"the .frd was not read, so the record has no [frd] block: {exc}")
    out_dir = args.out.parent
    out_dir.mkdir(parents=True, exist_ok=True)  # a coupon started from its input form has no verification/ yet
    record = {
        "title": f"{spec.title}: CalculiX {args.version} S8R against the kernel",
        "units": deck_units_of(spec.units),  # the record compares decks, so it is in the deck's system (ADR-0061)
        "spec": Path(args.spec).resolve().relative_to(out_dir.resolve(), walk_up=True).as_posix(),
        "deck_kernel": args.deck_kernel.resolve().relative_to(out_dir.resolve(), walk_up=True).as_posix(),
        "deck_reference": args.deck_reference.resolve().relative_to(out_dir.resolve(), walk_up=True).as_posix(),
        "deck_kernel_sha256": sha256_of(args.deck_kernel),
        "deck_reference_sha256": sha256_of(args.deck_reference),
        "solver": {"name": "calculix", "version": args.version, "element_type": "S8R", "run_by": args.run_by, "run_date": args.run_date,
                   "machine": args.machine, "source": "dat",
                   "conventions": args.conventions.resolve().relative_to(out_dir.resolve(), walk_up=True).as_posix(), "notes": args.notes},
        "known_differences": KNOWN_DIFFERENCES_BENDING if model.bending else KNOWN_DIFFERENCES_STIFF_NORMAL if stiff else KNOWN_DIFFERENCES,
        "expected": expected,
        **({"frd": frd} if frd else {}),
    }
    args.out.write_text(format_record(record), encoding="utf-8", newline="\n")
    counts = {k: (len(v) if isinstance(v, dict) else 1) for k, v in expected.items() if k not in ("tolerance", "floor")}
    print("written", args.out, counts)


if __name__ == "__main__":
    main()
