import math
import random

import numpy

from ..materials.timber_species import species
from .wood_sections import resampled

SPRINGBACK = 0.06
SPREAD = 0.3
LAMINATE_RATIO = 40.0
LAMINATE_SOURCE = ("dry plies glued over a form bend to about 40 times their thickness, and a lamination springs back far less than solid wood, roughly by the "
                   "square of the ply count (estimates after bent-lamination practice; AH125 shows a veneer on the concave face saving poor bending stock)")
SPRINGBACK_SOURCE = "a steamed bend dried on its form opens by a few per cent when released, so chairmakers overbend the form by that share (10-20 % in practice; Peck, USDA Agriculture Handbook 125, 1957; Lemoine and Koch 1971); what is left is the scatter of the springback between pieces, about a third of it, and the maker springs the ends into their sockets"


def unit(vector):
    length = numpy.linalg.norm(vector)
    return vector / length if length > 1e-12 else vector


def rotation(axis, angle):
    axis = unit(axis)
    x, y, z = axis
    c, s, t = math.cos(angle), math.sin(angle), 1.0 - math.cos(angle)
    return numpy.array([[t * x * x + c, t * x * y - s * z, t * x * z + s * y], [t * x * y + s * z, t * y * y + c, t * y * z - s * x],
                        [t * x * z - s * y, t * y * z + s * x, t * z * z + c]])


def tightest_radius(path):
    best = math.inf
    for a, b, c in zip(path, path[1:], path[2:]):
        ab, bc, ca = numpy.linalg.norm(b - a), numpy.linalg.norm(c - b), numpy.linalg.norm(a - c)
        area = numpy.linalg.norm(numpy.cross(b - a, c - a)) / 2.0
        if area > 1e-12:
            best = min(best, ab * bc * ca / (4.0 * area))
    return best


def sprung(path, share):
    tangents = [unit(b - a) for a, b in zip(path, path[1:])]
    lengths = [numpy.linalg.norm(b - a) for a, b in zip(path, path[1:])]
    out = [path[0].copy()]
    direction = tangents[0]
    for index, length in enumerate(lengths):
        if index:
            axis = numpy.cross(tangents[index - 1], tangents[index])
            angle = math.asin(min(1.0, numpy.linalg.norm(axis)))
            if numpy.dot(tangents[index - 1], tangents[index]) < 0.0:
                angle = math.pi - angle
            if numpy.linalg.norm(axis) > 1e-12:
                direction = rotation(axis, angle * (1.0 - share)) @ direction
        out.append(out[-1] + direction * length)
    return out


def pinned(form, released):
    total = sum(numpy.linalg.norm(b - a) for a, b in zip(form, form[1:]))
    miss = released[-1] - form[-1]
    out, travelled = [], 0.0
    for index, (shape, free) in enumerate(zip(form, released)):
        if index:
            travelled += numpy.linalg.norm(form[index] - form[index - 1])
        out.append(free - miss * (travelled / total))
    return out


def inward(path):
    step = max(1, len(path) // 8)
    a, b, c = path[0], path[min(step, len(path) - 1)], path[min(2 * step, len(path) - 1)]
    tangent = unit(path[1] - path[0])
    towards = (a + c) / 2.0 - b
    towards = towards - numpy.dot(towards, tangent) * tangent
    if numpy.linalg.norm(towards) < 1e-9:
        return None
    return unit(towards)


def bend(form, thickness, species_name, share, seed=0, plies=1):
    path, total = resampled(form)
    radius = tightest_radius(path)
    if plies > 1:
        least = LAMINATE_RATIO * thickness / plies
        share = share / (plies * plies)
        what = f"{plies} plies of {thickness / plies * 1000:.1f} mm"
    else:
        least = species(species_name).bending_ratio * thickness
        what = f"{species_name} {thickness * 1000:.0f} mm thick"
    if radius < least:
        raise ValueError(f"{what} breaks below a radius of {least * 1000:.0f} mm; the form bends to {radius * 1000:.0f} mm")
    miss = share * random.Random(f"bend:{seed}").uniform(-SPREAD, SPREAD)
    released = pinned(path, sprung(path, miss))
    return released, {"form_length": round(total, 4), "tightest_radius": round(radius, 4), "least_radius": round(least, 4), "springback": share,
                      "form_overbend": round(share / (1.0 - share), 4), "springback_left": round(miss, 4),
                      "springback_source": SPRINGBACK_SOURCE if plies == 1 else LAMINATE_SOURCE, "plies": plies, "largest_offset_from_form": round(max(float(numpy.linalg.norm(a - b)) for a, b in zip(path, released)), 4)}
