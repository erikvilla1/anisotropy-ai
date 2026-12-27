"""The product's example wing as the wing page opens with it (engine/examples/example-wing.toml, `lib/wing-choices.json`), without its title
and source: a plan's card says which of a run's values are still the example's (ADR-0251). A test holds it to the engine's file."""

from typing import Any

EXAMPLE: dict[str, Any] = {
    "units": "SI",
    "geometry": {"half_span": 2.0, "chord": 0.45, "airfoil": "naca-2412", "front_spar": 0.25, "rear_spar": 0.65, "rib_spacing": 0.5},
    "material": {"library": "im7-8552", "strengths": "B-basis"},
    "skin": {"half_stack": [0, 45, -45, 0], "core_thickness": 6.0, "core_density": 48.0, "core_modulus": 500.0, "core_shear_modulus":
        300.0, "core_shear_strength": 1.5},
    "spar": {"half_stack": [45, -45, 0, 0]},
    "rib": {"half_stack": [45, -45]},
    "aerodynamics": {"aerodynamic_center": 0.25, "pitching_moment_coefficient": -0.05, "lift_curve_slope": 6.0},
    "envelope": {"gross_weight": 2700.0, "positive_load_factor": 3.8, "negative_load_factor": -1.52, "airspeed": "equivalent",
        "speed_unit": "m/s", "altitudes": [0.0, 3000.0], "ultimate_factor": 1.5, "proof_factor": 1.25, "criterion": "max_stress",
        "speeds": {"stall_flaps": 20.0, "stall_clean": 23.0, "cruise": 50.0, "dive": 70.0, "flutter": 84.0, "positive_maneuver": 44.8,
        "negative_maneuver": 28.4}, "gust": {"cruise_gust_speed": 15.24, "dive_gust_speed": 7.62, "lift_curve_slope_per_rad": 5.0,
        "wing_area": 1.8}, "aileron": {"span_start": 1.2, "span_end": 1.9, "down_delta_cl": 0.3, "down_delta_cm": -0.06, "up_delta_cl":
        -0.3, "up_delta_cm": 0.06, "roll_pull_up_fraction": 0.6667}},
}
