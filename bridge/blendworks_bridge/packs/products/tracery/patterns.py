import math

import numpy

from .curves import CHORD_ERROR, arc, circle_circle, counter_clockwise, line, nearest, polar, polygon
from .rose import rose_lights
from .sources import WHEEL_CENTRE, WHEEL_REACH, ROSE_CENTRE


def circle(centre, radius):
    return {"kind": "arc", "centre": numpy.asarray(centre, dtype=float), "radius": float(radius)}


def cusp_fillet(first, second, radius, away):
    grown = circle_circle(circle(first["centre"], first["radius"] + radius), circle(second["centre"], second["radius"] + radius))
    centre = max(grown, key=lambda candidate: float(numpy.linalg.norm(candidate - away)))
    touch = [c["centre"] + (centre - c["centre"]) / numpy.linalg.norm(centre - c["centre"]) * c["radius"] for c in (first, second)]
    return centre, touch


def cusped(foils, cusp, inner):
    count = len(foils)
    ends = []
    fillets = []
    for k in range(count):
        first, second = foils[k], foils[(k + 1) % count]
        meeting = circle_circle(first, second)
        point = max(meeting, key=lambda candidate: float(numpy.linalg.norm(candidate - inner[k])))
        if cusp > 0.0:
            centre, touch = cusp_fillet(first, second, cusp, inner[k])
            ends.append(touch)
            fillets.append((centre, touch))
        else:
            ends.append([point, point])
            fillets.append(None)
    loop = []
    for k in range(count):
        loop.append(arc(foils[k]["centre"], foils[k]["radius"], ends[k - 1][1], ends[k][0], 1.0))
        if fillets[k] is not None:
            centre, touch = fillets[k]
            loop.append(arc(centre, cusp, touch[0], touch[1], -1.0))
    return loop


def foiled(centre, bound, foils, cusp, phase):
    if bound <= 2.0 * cusp:
        raise ValueError(f"no room for a foiled opening within {max(bound, 0.0) * 1000:.1f} mm")
    centre = numpy.asarray(centre, dtype=float)
    circles = [circle(polar(centre, bound / 2.0, phase + math.tau * k / foils), bound / 2.0) for k in range(foils)]
    return counter_clockwise(cusped(circles, cusp, [centre] * foils))


def head_on(ring, inside, outside):
    def candidate(radius, branch):
        return circle_circle(circle(ring["centre"], ring["radius"] - radius), circle(inside["centre"], inside["radius"] - radius))[branch]

    high = min(ring["radius"], inside["radius"])
    step = high / 400.0
    branch = max((0, 1), key=lambda side: float(numpy.linalg.norm(candidate(step, side) - outside["centre"])))

    def gap(radius):
        return float(numpy.linalg.norm(candidate(radius, branch) - outside["centre"])) - outside["radius"] - radius

    low = 0.0
    probe = step
    while probe < high and gap(probe) > 0.0:
        low, probe = probe, probe + step
    high = min(probe, high)
    for _ in range(60):
        middle = (low + high) / 2.0
        low, high = (middle, high) if gap(middle) > 0.0 else (low, middle)
    radius = (low + high) / 2.0
    return candidate(radius, branch), radius


def mouchette(ring, inside, outside, tail_guide):
    tail = nearest(circle_circle(inside, outside), tail_guide)
    head, radius = head_on(ring, inside, outside)
    first = inside["centre"] + (head - inside["centre"]) / numpy.linalg.norm(head - inside["centre"]) * inside["radius"]
    second = outside["centre"] + (head - outside["centre"]) / numpy.linalg.norm(head - outside["centre"]) * outside["radius"]
    loop = [arc(outside["centre"], outside["radius"], tail, second, -1.0), arc(head, radius, second, first, 1.0), arc(inside["centre"], inside["radius"], first, tail, 1.0)]
    return counter_clockwise(loop), {"head": head, "head_radius": radius, "tail": tail}


def wheel(centre, radius, bar, foils, cusp, phase):
    centre = numpy.asarray(centre, dtype=float)
    bound = radius - bar
    middle = WHEEL_CENTRE["value"] * bound
    inner = middle + bar
    reach = WHEEL_REACH["value"] * bound
    pitch = math.tau / foils
    spread = (inner + reach) / (2.0 * math.cos(pitch / 2.0))
    spoke = math.hypot((reach - inner) / 2.0, spread * math.sin(pitch / 2.0))
    ring = circle(centre, bound)
    lights = []
    for k in range(foils):
        across = phase + pitch * (k + 0.5)
        inside = circle(polar(centre, spread, phase + pitch * (k + 1)), spoke - bar / 2.0)
        outside = circle(polar(centre, spread, phase + pitch * k), spoke + bar / 2.0)
        loop, _ = mouchette(ring, inside, outside, polar(centre, inner, across))
        lights.append((f"mouchette {k}", loop))
    return [("centre", foiled(centre, min(middle, innermost(centre, lights) - bar), foils, cusp, phase))] + lights


def rose(centre, radius, bar, foils, cusp, phase):
    centre = numpy.asarray(centre, dtype=float)
    bound = radius - bar
    middle = ROSE_CENTRE["value"] * bound
    lights = rose_lights(centre, bound, middle, bar, foils, cusp, phase)
    return [("centre", foiled(centre, min(middle, innermost(centre, lights) - bar), foils, cusp, phase))] + lights


def innermost(centre, lights):
    return min(float(numpy.linalg.norm(polygon(loop) - centre, axis=1).min()) for _, loop in lights) - CHORD_ERROR


def tracery(spec):
    phase = math.pi / 2.0
    pattern = spec["pattern"]
    if pattern in ("trefoil", "quatrefoil", "cinquefoil"):
        count = {"trefoil": 3, "quatrefoil": 4, "cinquefoil": 5}[pattern]
        return [(pattern, foiled(spec["centre"], spec["radius"] - spec["bar"], count, spec["cusp"], phase))]
    build = wheel if pattern == "wheel" else rose
    made = build(spec["centre"], spec["radius"], spec["bar"], spec["foils"], spec["cusp"], phase)
    bound = spec["radius"] - spec["bar"]
    reach = max(float(numpy.linalg.norm(polygon(loop) - numpy.asarray(spec["centre"], dtype=float), axis=1).max()) for _, loop in made)
    if reach > bound + CHORD_ERROR:
        raise ValueError(f"a {pattern} of {spec['foils']} foils reaches {reach * 1000:.1f} mm from its centre, past its {bound * 1000:.1f} mm ring; "
                         f"give it more foils")
    return made


def outline(points):
    points = [numpy.asarray(p, dtype=float) for p in points]
    return counter_clockwise([line(a, b) for a, b in zip(points, points[1:] + points[:1])])
