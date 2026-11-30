"""Stair geometry from the rise and going rules: the number of risers, the rise and going that keep 2R + G, rise, going
and pitch inside the ranges of Approved Document K and DIN 18065."""

import math

from . import building_standards
from ...core.errors import bad_args


def check(rise, going):
    step_rule = 2.0 * rise + going
    pitch = math.degrees(math.atan2(rise, going))
    problems = []
    for key, value in (("stair_rise", rise), ("stair_going", going), ("stair_step_rule", step_rule)):
        if not building_standards.within(key, value):
            entry = building_standards.STANDARDS[key]
            problems.append(f"{key} {value:.3f} m is outside {entry.low} to {entry.high} m")
    if pitch > building_standards.STANDARDS["stair_pitch"].high + 1e-9:
        problems.append(f"pitch {pitch:.1f} degrees is steeper than {building_standards.STANDARDS['stair_pitch'].high}")
    return {"rise": rise, "going": going, "step_rule": step_rule, "pitch": pitch, "problems": problems}


def solve(total_rise, rise=None, going=None, nosing=None, handrail=None):
    """Risers of equal height for the total rise, as near the comfortable rise as the range allows, and the going that
    puts 2R + G at its comfortable 630 mm, both kept inside their ranges."""
    low, high = building_standards.STANDARDS["stair_rise"].low, building_standards.STANDARDS["stair_rise"].high
    target = rise if rise is not None else building_standards.value("stair_rise")
    fewest = math.ceil(total_rise / high - 1e-9)
    most = math.floor(total_rise / low + 1e-9)
    if fewest > most:
        raise bad_args(f"no whole number of risers between {low} and {high} m makes {total_rise} m")
    count = min(range(fewest, most + 1), key=lambda n: abs(total_rise / n - target))
    actual = total_rise / count
    if going is None:
        going_range = building_standards.STANDARDS["stair_going"]
        going = min(max(building_standards.value("stair_step_rule") - 2.0 * actual, going_range.low), going_range.high)
    result = check(actual, going)
    for key, value in (("nosing", nosing), ("handrail_height", handrail)):
        if value is not None and not building_standards.within(key, value):
            entry = building_standards.STANDARDS[key]
            result["problems"].append(f"{key} {value:.3f} m is outside {entry.low} to {entry.high} m")
    if result["problems"]:
        raise bad_args("the stair breaks the rules: " + "; ".join(result["problems"]))
    result["risers"] = count
    result["treads"] = count - 1
    return result


def flights(count, shape):
    """Risers per flight: all in one for a straight stair; for a quarter turn, split at the landing, the lower flight the
    longer one."""
    if shape == "straight":
        return [count]
    lower = (count + 1) // 2
    return [lower, count - lower]
