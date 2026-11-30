"""The exposure reference of the scene-linear unit: EV100 15 at exposure 0, metered by ISO 2720 as 18 % grey."""

METER_CONSTANT = 12.5
MID_GREY = 0.18
REFERENCE_EV = 15.0


def scene_unit():
    """cd/m2 of one scene-linear unit: exposure 0 stands for EV100 15, metered by ISO 2720 (K = 12.5) as 18 % grey."""
    return 2.0 ** REFERENCE_EV * METER_CONSTANT / 100.0 / MID_GREY
