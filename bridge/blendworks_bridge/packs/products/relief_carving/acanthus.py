import math

import numpy

from .blade import Blade, half_width, outline_points
from .limits import LENGTH_SPREAD, WIDTH_SPREAD
from .rosette import Levels, polar, rosette, varied

FLOWER_SHARE = 0.3
FLOWER_PETALS = 10
LOBE_FROM = 0.16
LOBE_TO = 0.74
LOBE_TURN = (math.radians(58.0), math.radians(26.0))
LOBE_SHAPE = (0.3, 0.85)
LOBE_LENGTH = 0.45
LOBE_FILL = 0.7
LEAST_SINE = 0.35
FINGER_TURN = math.radians(17.0)
FINGER_SHARE = 0.78
FINGER_WIDTH = 0.36
ROOT_SHARE = 0.35
EYE_SHARE = 0.065
LEAST_EYE = 0.0006
FRIEZE_PITCH = 0.62
FRIEZE_LENGTH = 1.6
FRIEZE_END = 0.04
FRIEZE_TILT = math.radians(8.0)


def finger(root, angle, length, width, levels, crest, bend):
    return Blade(start=root, angle=angle, length=length, width=width, base_z=levels.at(0.3), crest_z=levels.at(crest), tip_z=levels.at(0.12),
                 crest_at=0.8, widest_at=0.5, tip="round", curl=3.0, crown=-0.35, bend=bend, floor_z=levels.floor, ceiling_z=levels.top)


def lobe(root, angle, length, width, levels, crest, rng, side):
    blades = []
    for turn, share, step, shift in ((-FINGER_TURN, FINGER_SHARE, 0.03, 0.07), (0.0, 1.0, 0.0, 0.0), (FINGER_TURN, FINGER_SHARE, -0.04, 0.04)):
        start = (root[0] + math.cos(angle) * length * shift, root[1] + math.sin(angle) * length * shift)
        blades.append(finger(start, angle + turn * side, varied(rng, length * share, LENGTH_SPREAD), varied(rng, width * FINGER_WIDTH, WIDTH_SPREAD), levels,
                             crest + step, -0.1 * side))
    return blades


def crossings(first, second):
    a, b = first, numpy.roll(first, -1, axis=0)
    c, d = second, numpy.roll(second, -1, axis=0)
    r, s = b - a, d - c
    denominator = r[:, None, 0] * s[None, :, 1] - r[:, None, 1] * s[None, :, 0]
    offset = c[None, :, :] - a[:, None, :]
    safe = numpy.where(numpy.abs(denominator) > 1e-18, denominator, 1.0)
    t = (offset[:, :, 0] * s[None, :, 1] - offset[:, :, 1] * s[None, :, 0]) / safe
    u = (offset[:, :, 0] * r[:, None, 1] - offset[:, :, 1] * r[:, None, 0]) / safe
    hit = (numpy.abs(denominator) > 1e-18) & (t >= 0.0) & (t <= 1.0) & (u >= 0.0) & (u <= 1.0)
    rows, columns = numpy.nonzero(hit)
    return a[rows] + t[rows, columns][:, None] * r[rows]


def notch_eye(forward, backward, root, direction, radius, levels):
    points = crossings(outline_points(forward), outline_points(backward))
    if not len(points):
        return None
    side = numpy.array([-direction[1], direction[0]])
    lateral = (points - numpy.asarray(root)) @ side
    point = points[int(numpy.argmax(numpy.abs(lateral)))]
    inward = -side * numpy.sign(lateral[int(numpy.argmax(numpy.abs(lateral)))])
    return tuple(point + inward * radius * 0.5), radius, levels.at(0.15)


def leaf(root, angle, length, reach, lobes, levels, rng, lift=0.0):
    direction = (math.cos(angle), math.sin(angle))
    side_of = (-direction[1], direction[0])
    body = Blade(start=root, angle=angle, length=length * 0.9, width=reach * 0.5, base_z=levels.at(0.5 + lift), crest_z=levels.at(0.78 + lift),
                 tip_z=levels.at(0.3), crest_at=0.35, widest_at=0.5, tip="round", curl=1.6, crown=0.65, floor_z=levels.floor, ceiling_z=levels.top)
    rib = Blade(start=root, angle=angle, length=length * 0.82, width=max(reach * 0.07, 0.0006), base_z=levels.at(0.86 + lift), crest_z=levels.at(0.95 + lift),
                tip_z=levels.at(0.45), crest_at=0.3, widest_at=0.15, tip="point", curl=1.4, crown=0.6, floor_z=levels.floor, ceiling_z=levels.top)
    blades = [body, rib]
    eyes = []
    spots = [LOBE_FROM + (LOBE_TO - LOBE_FROM) * index / (lobes - 1) for index in range(lobes)]
    for side in (-1.0, 1.0):
        made = []
        for index, spot in enumerate(spots):
            share = index / (lobes - 1)
            turn = varied(rng, LOBE_TURN[0] + (LOBE_TURN[1] - LOBE_TURN[0]) * share, 0.06)
            offset = float(half_width(body, spot / 0.9)) * ROOT_SHARE
            room = (reach - offset) / max(math.sin(turn), LEAST_SINE) * (LOBE_FILL + (1.0 - LOBE_FILL) * math.sin(math.pi * (LOBE_SHAPE[0] + (LOBE_SHAPE[1] - LOBE_SHAPE[0]) * share)))
            size = varied(rng, min(room, length * LOBE_LENGTH), LENGTH_SPREAD)
            base = (root[0] + direction[0] * length * spot + side_of[0] * side * offset, root[1] + direction[1] * length * spot + side_of[1] * side * offset)
            made.append(lobe(base, angle + side * turn, size, size * 0.62, levels, 0.62 + lift + 0.04 * share, rng, side))
        for back, front in zip(made, made[1:]):
            eye = notch_eye(back[0], front[2], root, direction, max(LEAST_EYE, reach * EYE_SHARE), levels)
            if eye is not None:
                eyes.append(eye)
        blades += [finger_blade for made_lobe in made for finger_blade in made_lobe]
    tip = (root[0] + direction[0] * length * 0.78, root[1] + direction[1] * length * 0.78)
    blades += lobe(tip, angle, length * 0.22, length * 0.16, levels, 0.7 + lift, rng, 1.0)
    return blades, eyes


def acanthus(centre, outer, leaves, lobes, flower_rings, kind, levels, rng, petals=FLOWER_PETALS):
    flower = outer * FLOWER_SHARE
    blades, eyes = [], []
    for index in range(leaves):
        angle = (index + 0.5) * math.tau / leaves
        start = flower * 0.75
        reach = (start + (outer - start) * 0.5) * math.sin(math.pi / leaves) * 1.3
        made, holes = leaf(polar(centre, start, angle), angle, outer - start, reach, lobes, levels, rng, lift=0.0 if index % 2 == 0 else -0.06)
        blades += made
        eyes += holes
    petals_made, _ = rosette(centre, flower, flower_rings, petals, kind, Levels(levels.ground, levels.at(0.5), levels.top), rng)
    return blades + petals_made, eyes


def frieze(field, height, lobes, levels, rng, inset):
    low, high = field.bounds(-inset)
    pitch = height * FRIEZE_PITCH
    length = pitch * FRIEZE_LENGTH
    state = rng.getstate()
    single, _ = leaf_band(0.0, 1, pitch, length, height, lobes, levels, rng, field.centre[1])
    points = numpy.concatenate([outline_points(blade) for blade in single])
    reach = (float(points[:, 0].min()), float(points[:, 0].max()))
    room = high[0] - low[0] - 2.0 * height * FRIEZE_END
    count = max(1, int((room - (reach[1] - reach[0])) // pitch) + 1)
    while True:
        rng.setstate(state)
        start = field.centre[0] - ((count - 1) * pitch + reach[0] + reach[1]) / 2.0
        blades, eyes = leaf_band(start, count, pitch, length, height, lobes, levels, rng, field.centre[1])
        points = numpy.concatenate([outline_points(blade) for blade in blades])
        if count == 1 or (points[:, 0].min() >= low[0] + height * FRIEZE_END and points[:, 0].max() <= high[0] - height * FRIEZE_END):
            return blades, eyes
        count -= 1


def leaf_band(start, count, pitch, length, height, lobes, levels, rng, middle):
    blades, eyes = [], []
    for index in range(count):
        tilt = FRIEZE_TILT if index % 2 == 0 else -FRIEZE_TILT
        root = (start + index * pitch, middle - math.sin(tilt) * length * 0.45)
        made, holes = leaf(root, tilt, length, height * 0.44, lobes, levels, rng, lift=0.0 if index % 2 == 0 else -0.05)
        blades += made
        eyes += holes
    return blades, eyes
