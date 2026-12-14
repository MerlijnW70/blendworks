import math
from dataclasses import dataclass

from .blade import Blade
from .limits import CREST_SPREAD, LENGTH_SPREAD, WIDTH_SPREAD

TOP_SHARE = 0.03
LEAST_FLOOR = 0.0004
FLOOR_SHARE = 0.06
CENTRE_SHARE = {1: 0.34, 2: 0.28, 3: 0.24, 4: 0.21}
TUCK = 0.55
PETAL_GAP = 1.12
SEED_PITCH = 0.3
SEED_SHARE = 0.42
HEART_APART = 0.36
SEPAL_SHARE = 0.11
HEART_SHARE = 0.62
HEART_CROWN = 0.1
INNER_GAP = 0.8
HEART_REST = 0.12
INNER_REST = 0.58
PETAL_CUP = 0.35
PETAL_CURL = 1.0
TIP_SHARE = 0.02
RING_LOW = 0.4
RING_RISE = 0.3


@dataclass
class Levels:
    ground: float
    floor: float
    top: float

    def at(self, share):
        return self.floor + (self.top - self.floor) * share


def levels_of(depth):
    return Levels(-depth, -depth + max(LEAST_FLOOR, FLOOR_SHARE * depth), -TOP_SHARE * depth)


def varied(rng, value, spread):
    return value * (1.0 + rng.uniform(-spread, spread))


def polar(centre, radius, angle):
    return (centre[0] + radius * math.cos(angle), centre[1] + radius * math.sin(angle))


def petal_ring(centre, inner, outer, count, offset, crest, levels, rng, tip="round", heart=False, gap=PETAL_GAP, rest=HEART_REST):
    blades = []
    pitch = math.tau / count
    for index in range(count):
        angle = offset + index * pitch
        length = varied(rng, outer - inner, LENGTH_SPREAD)
        widest = inner + 0.6 * length
        width = varied(rng, widest * math.sin(pitch / 2.0) * gap, WIDTH_SPREAD)
        crest_at = 0.5 + rng.uniform(-CREST_SPREAD, CREST_SPREAD)
        for side in ((-1.0, 1.0) if heart else (0.0,)):
            root = polar(centre, inner, angle)
            apart = side * width * HEART_APART
            root = (root[0] - math.sin(angle) * apart, root[1] + math.cos(angle) * apart)
            blades.append(Blade(start=root, angle=angle, length=length, width=width * (HEART_SHARE if heart else 1.0),
                                base_z=levels.at(crest - 0.25), crest_z=levels.at(crest), tip_z=levels.at(rest if heart else TIP_SHARE), crest_at=crest_at, widest_at=0.6,
                                tip=tip, curl=1.8 if heart else PETAL_CURL, crown=HEART_CROWN if heart else -PETAL_CUP, floor_z=levels.floor))
    return blades


def disk(centre, radius, base, crest, levels, crown, floor=None):
    return Blade(start=(centre[0] - radius, centre[1]), angle=0.0, length=2.0 * radius, width=radius, base_z=base, crest_z=crest, tip_z=base,
                 crest_at=0.5, widest_at=0.5, tip="round", curl=2.0, crown=crown, floor_z=levels.floor if floor is None else floor)


def centre_blades(centre, radius, kind, levels):
    if kind == "dome":
        return [disk(centre, radius, levels.at(0.72), levels.top, levels, 0.45)]
    if kind == "button":
        return [disk(centre, radius, levels.at(0.88), levels.top, levels, 0.12)]
    button = levels.at(0.8)
    blades = [disk(centre, radius, levels.at(0.74), button, levels, 0.1)]
    pitch = radius * SEED_PITCH
    seed = pitch * SEED_SHARE
    reach = int(math.ceil(radius / pitch)) + 1
    for row in range(-reach, reach + 1):
        for column in range(-reach, reach + 1):
            x = (column + 0.5 * (row % 2)) * pitch
            y = row * pitch * math.sqrt(3.0) / 2.0
            if math.hypot(x, y) <= radius - seed * 1.6:
                spot = (centre[0] + x, centre[1] + y)
                blades.append(disk(spot, seed, button + 0.0002, levels.top, levels, 0.5, floor=button + 0.0001))
    return blades


def rosette(centre, outer, rings, petals, kind, levels, rng):
    inner = outer * CENTRE_SHARE[rings]
    step = (outer - inner) / rings
    blades = []
    for ring in range(rings):
        out = outer - ring * step
        start = max(out - step * (1.0 + TUCK), inner * 0.4)
        crest = RING_LOW + RING_RISE * (ring + 1) / rings
        blades += petal_ring(centre, start, out, petals, (ring % 2) * math.pi / petals, crest, levels, rng)
    return blades + centre_blades(centre, inner, kind, levels), []


def tudor_rose(centre, outer, kind, levels, rng):
    inner = outer * 0.24
    blades = []
    for index in range(5):
        angle = math.pi / 2.0 + math.pi / 5.0 + index * math.tau / 5.0
        length = varied(rng, outer * 0.5, LENGTH_SPREAD)
        blades.append(Blade(start=polar(centre, outer * 0.52, angle), angle=angle, length=length, width=varied(rng, outer * SEPAL_SHARE, WIDTH_SPREAD),
                            base_z=levels.at(0.3), crest_z=levels.at(0.38), tip_z=levels.at(0.1), crest_at=0.35, widest_at=0.3, tip="point",
                            curl=1.4, crown=0.5, floor_z=levels.floor))
    blades += petal_ring(centre, inner * 0.8, outer * 0.86, 5, math.pi / 2.0, 0.5, levels, rng, heart=True, gap=0.95)
    blades += petal_ring(centre, inner * 0.6, outer * 0.6, 5, math.pi / 2.0 + math.pi / 5.0, 0.86, levels, rng, heart=True, gap=INNER_GAP, rest=INNER_REST)
    return blades + centre_blades(centre, inner, kind, levels), []
