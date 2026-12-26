"""Where a job's seconds go, piece by piece (ADR-0170 amendment): the seconds each named piece of a solve took, added up over a
process, so a job can file them beside its stages' (`part_job`: the `timings` of its progress and of its row in the jobs table).

A stage says when a job moved on (`check`, `mesh`, `solve`, `read`, `refine`, `twin`); one stage can hold several solves, and the
last holds the second solver's whole check and the files written after it. The pieces say what the seconds were spent on whichever
stage they fell in: meshing the part, assembling the stiffness, solving the equations, reading the answer, CalculiX's own run
(the second solver's, or the answer's where CalculiX answers the part), reading what it printed, the files. Pieces are timed with `time.perf_counter` around the call itself and do not overlap, so
their sum is at most the job's seconds and the rest is everything not named. Timing a piece changes nothing it computes.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager

PIECES = ("geometry_mesh_s", "assemble_s", "equation_solve_s", "read_answer_s", "corner_check_s", "buckling_beside_s", "calculix_deck_s",
          "calculix_run_s", "calculix_read_s", "twin_compare_s", "standing_s", "model_files_s", "result_field_s")  # every name ends `_s`: the page's steps read
# a job's timings and leave out the names that do (lib/studio-copy.ts `stepSeconds`), so a piece is never counted as a step
_seconds: dict[str, float] = {}
_open: list[str] = []


@contextmanager
def timed(piece: str) -> Iterator[None]:
    """The seconds of the block added to `piece`. A piece opened inside another is the outer one's, whole, and adds nothing of its
    own, so no second is counted twice (the corners' check is one more solve of the finest mesh: its assembly, its equations and its
    reading are the check's seconds, not the answer's)."""
    if piece not in PIECES:
        raise ValueError(f"No piece {piece!r}: the pieces are {PIECES}")
    outer = bool(_open)
    began = time.perf_counter()
    _open.append(piece)
    try:
        yield
    finally:
        _open.pop()
        if not outer:
            _seconds[piece] = _seconds.get(piece, 0.0) + time.perf_counter() - began


def pieces() -> dict[str, float]:
    """The seconds of every piece timed so far in this process, to a tenth, in `PIECES`' order; a piece never timed is left out."""
    return {piece: round(_seconds[piece], 1) for piece in PIECES if piece in _seconds}


def reset() -> None:
    """Forget what was timed (a test's, and a process that runs more than one job)."""
    _seconds.clear()
    _open.clear()
