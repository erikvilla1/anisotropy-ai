"""More words a plate is stated in that the readers now take (made-up statements): a number times a power of ten (ADR-0139 amendment
8) and the ply angle said as the one between the fibres and an axis (ADR-0088 amendment 20)."""
from __future__ import annotations

from decimal import Decimal

from anisotropy_api import planner, setup_tools
from anisotropy_api.proposals import angle_reference, number_of, numbers_written
from test_plate_axes_and_fibres import PANEL
from test_planner import step


def test_a_number_times_a_power_of_ten_is_one_number():
    assert numbers_written("Ex = 21.5 x 10^6 psi and Ey = 1.6×10^6") == [Decimal("2.15E+7"), Decimal("1.6E+6")]
    assert number_of("3.3 * 10**-4") == Decimal("0.00033") and number_of("7 x 10^(-2)") == Decimal("0.07")
    assert setup_tools._decimal("21.5 x 10^6") == Decimal("21500000")
    assert numbers_written("a 300 x 10 mm strip") == [Decimal(300), Decimal(10)]  # no power: two sizes


def test_a_modulus_written_times_a_power_of_ten_is_set_in_the_unit_beside_it():
    sentence = "The ply has Ex = 21.5 x 10^6 psi. Solve it."
    kept = planner.check_plan({"steps": [step("material", "Ex = 21.5 x 10^6 psi", key="own_E1", value="21.5 x 10^6", unit="psi"),
                                         step("run", "Solve it")], "question": None, "unread": []}, sentence, PANEL)
    assert kept.ok, kept.reasons
    bare = planner.check_plan({"steps": [step("material", "Ex = 21.5 x 10^6 psi", key="own_E1", value="21.5 x 10^6"),
                                         step("run", "Solve it")], "question": None, "unread": []}, sentence, PANEL)
    assert bare.reasons == ["step 1: the sentence writes 21500000 psi, and the step gives it with no unit"]


def test_the_angle_said_as_the_one_between_the_fibres_and_an_axis_counts_from_that_axis():
    assert angle_reference("Plies 0/90/90/0, each angle measured between the fibre direction and the y axis.") == "y"
    assert angle_reference("Plies 0/90/90/0, the angles being those between the x axis and the fibres.") == "x"
