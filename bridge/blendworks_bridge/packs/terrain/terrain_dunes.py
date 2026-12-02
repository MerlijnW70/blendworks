"""Python reference of the dune kernel: slabs of sand picked at random, blown hop by hop downwind until they settle, with the shadow zone and local avalanching, in the kernel's order."""

import math
from ...core.grid_steps import CLOCKWISE

MASK = (1 << 64) - 1
NEIGHBOURS = CLOCKWISE
SETTLE_BUDGET = 10_000


class Random:
    def __init__(self, seed):
        self.state = seed & MASK

    def next(self):
        self.state = (self.state + 0x9E3779B97F4A7C15) & MASK
        value = self.state
        value = ((value ^ (value >> 30)) * 0xBF58476D1CE4E5B9) & MASK
        value = ((value ^ (value >> 27)) * 0x94D049BB133111EB) & MASK
        return value ^ (value >> 31)

    def uniform(self):
        return (self.next() >> 11) * (1.0 / 9007199254740992.0)


def half_away(value):
    return int(math.copysign(math.floor(abs(value) + 0.5), value))


class Field:
    def __init__(self, rows, columns, spacing, ground):
        self.rows, self.columns, self.spacing, self.ground = rows, columns, spacing, ground

    def shifted(self, cell, dr, dc):
        return ((cell // self.columns + dr) % self.rows) * self.columns + (cell % self.columns + dc) % self.columns

    def shadowed(self, sand, cell, hop, law):
        here = self.ground[cell] + sand[cell]
        length = math.sqrt(hop[0] * hop[0] + hop[1] * hop[1])
        if length == 0.0:
            return False
        unit = (hop[0] / length, hop[1] / length)
        for reach in range(1, law["reach"] + 1):
            dc, dr = half_away(unit[0] * reach), half_away(unit[1] * reach)
            distance = math.sqrt(dc * dc + dr * dr) * self.spacing
            upwind = self.shifted(cell, -dr, -dc)
            if self.ground[upwind] + sand[upwind] - law["shadow_tangent"] * distance > here + 0.5 * law["slab"]:
                return True
        return False

    def settle(self, sand, start, tangent, slab):
        stack, budget = [start], SETTLE_BUDGET
        diagonal = math.sqrt(2.0) * self.spacing
        while stack and budget > 0:
            cell = stack.pop()
            budget -= 1
            best, target = 0.0, cell
            for dr, dc in NEIGHBOURS:
                other = self.shifted(cell, dr, dc)
                distance = diagonal if dr and dc else self.spacing
                excess = ((self.ground[cell] + sand[cell]) - (self.ground[other] + sand[other])) - tangent * distance
                if excess > best:
                    best, target = excess, other
            if target == cell or sand[cell] < slab:
                continue
            sand[cell] -= slab
            sand[target] += slab
            stack.append(target)
            stack.extend(self.shifted(cell, dr, dc) for dr, dc in NEIGHBOURS)
            stack.append(cell)


def wind_of(law, draw):
    total = 0.0
    for index, share in enumerate(law["shares"]):
        total += share
        if draw < total or index + 1 == len(law["shares"]):
            return law["hops"][2 * index], law["hops"][2 * index + 1]
    return 0, 0


def dune_field(rows, columns, spacing, ground, sand, plants, law):
    if law["slab"] > law["repose_tangent"] * spacing:
        raise ValueError("a slab must be thinner than the rise of the repose slope over one cell, or avalanches would swing back")
    field = Field(rows, columns, spacing, list(ground))
    sand = list(sand)
    draws = Random(law["seed"])
    count = rows * columns
    moved = 0
    for _ in range(law["picks"]):
        hop = wind_of(law, draws.uniform())
        cell = draws.next() % count
        if sand[cell] < law["slab"] or plants[cell] >= law["held_cover"] or field.shadowed(sand, cell, hop, law):
            continue
        sand[cell] -= law["slab"]
        field.settle(sand, cell, law["repose_tangent"], law["slab"])
        at = cell
        for _ in range(law["most_hops"]):
            at = field.shifted(at, hop[1], hop[0])
            chance = law["settle_sand"] if sand[at] > 0.0 else law["settle_bare"]
            chance = chance + (1.0 - chance) * plants[at]
            draw = draws.uniform()
            if field.shadowed(sand, at, hop, law) or draw < chance:
                break
        sand[at] += law["slab"]
        field.settle(sand, at, law["repose_tangent"], law["slab"])
        moved += 1
    return sand, moved
