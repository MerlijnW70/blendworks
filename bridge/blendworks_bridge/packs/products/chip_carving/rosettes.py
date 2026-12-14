import math

from .motifs import straight
from .crescents import crescent, turned
from .plane2d import polygon_gap
from .sources import ROSETTE, SWIRL

SEARCH_STEPS = 40


def polar(centre, radius, angle):
    return (centre[0] + radius * math.cos(angle), centre[1] + radius * math.sin(angle))


def star_ring(centre, radius, points, turn):
    step = math.tau / points
    tips = [polar(centre, radius, turn + k * step) for k in range(points)]
    inner = [polar(centre, radius * ROSETTE["inner"]["star"], turn + k * step) for k in range(points)]
    valleys = [polar(centre, radius * ROSETTE["valley"], turn + (k + 0.5) * step) for k in range(points)]
    chips = []
    for k in range(points):
        chips += [straight(valleys[k - 1], tips[k], inner[k]), straight(inner[k], tips[k], valleys[k]), straight(tips[k], tips[(k + 1) % points], valleys[k])]
    return chips


def compass_ring(centre, radius, points, turn):
    step = math.tau / points
    outer = [polar(centre, radius, turn + k * step) for k in range(points)]
    inner = [polar(centre, radius * ROSETTE["inner"]["compass"], turn + (k + 0.5) * step) for k in range(points)]
    chips = []
    for k in range(points):
        chips += [straight(outer[k], outer[(k + 1) % points], inner[k]), straight(inner[k - 1], inner[k], outer[k])]
    return chips


def swirl_ring(centre, radius, points, turn):
    step = math.tau / points
    start = polar(centre, radius * ROSETTE["inner"]["swirl"], turn)
    end = polar(centre, radius, turn + math.radians(SWIRL["sweep"]))
    chord = math.dist(start, end)
    ridge = SWIRL["ridge"] * min(chord, math.tau * radius * ROSETTE["inner"]["swirl"] / points)

    def fits(width):
        chip = crescent(start, end, SWIRL["bulge"], SWIRL["bulge"] - width)
        return polygon_gap(chip["outline"], turned(chip, centre, step)["outline"]) >= ridge

    low, high = 0.0, SWIRL["widest"]
    for _ in range(SEARCH_STEPS):
        middle = (low + high) / 2.0
        low, high = (middle, high) if fits(middle) else (low, middle)
    first = crescent(start, end, SWIRL["bulge"], SWIRL["bulge"] - max(low, 1e-3))
    return [first] + [turned(first, centre, k * step) for k in range(1, points)]


STYLES = {"star": star_ring, "compass": compass_ring, "swirl": swirl_ring}


def rosette(element):
    chips = []
    radius, turn = element["radius"], math.radians(element["turn"])
    for ring in range(element["rings"]):
        chips += STYLES[element["style"]](element["centre"], radius, element["points"], turn + ring * math.pi / element["points"])
        radius *= ROSETTE["inner"][element["style"]] * ROSETTE["nest"]
    return chips
