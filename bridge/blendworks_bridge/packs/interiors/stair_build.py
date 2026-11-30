"""Stair solids: treads with nosings, risers, closed strings, a landing for a quarter turn, newels, balusters and a
handrail at its height above the pitch line."""

import math

from mathutils import Matrix, Vector

from . import interior_mesh

ROLES = ("tread", "paint", "rail")
TREAD = 0.032
RISER = 0.018
STRING = 0.04
STRING_ABOVE = 0.06
STRING_BELOW = 0.28
NEWEL = 0.09
BALUSTER = 0.032
BALUSTER_GAP = 0.09
RAIL = (0.05, 0.06)


class Placed:
    """Boxes and plates in a flight's frame (x up the flight, y across, z up), mapped to the world."""

    def __init__(self, builder, matrix):
        self.builder = builder
        self.matrix = matrix

    def point(self, local):
        return tuple(self.matrix @ Vector(local))

    def solid(self, corners, role):
        for a, b, c, d in ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
            self.builder.face([self.point(corners[i]) for i in (a, b, c, d)], ROLES.index(role))

    def box(self, low, high, role):
        (x0, y0, z0), (x1, y1, z1) = low, high
        self.solid([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], role)

    def plate(self, outline, y0, y1, role):
        """A flat plate across y from an outline in (x, z)."""
        top = [self.point((x, y1, z)) for x, z in outline]
        bottom = [self.point((x, y0, z)) for x, z in outline]
        self.builder.face(top, ROLES.index(role))
        self.builder.face(bottom[::-1], ROLES.index(role))
        for index in range(len(outline)):
            j = (index + 1) % len(outline)
            self.builder.face([bottom[index], bottom[j], top[j], top[index]], ROLES.index(role))

    def beam(self, start, end, width, height, role):
        """A straight member of a width and height from one point to another, its height kept vertical."""
        direction = Vector(end) - Vector(start)
        along = direction.normalized()
        side = Vector((-along.y, along.x, 0.0))
        if side.length < 1e-6:
            side = Vector((1.0, 0.0, 0.0))
        side.normalize()
        up = along.cross(side).normalized()
        if up.z < 0:
            up = -up
        corners = []
        for base in (Vector(start), Vector(end)):
            for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                corners.append(tuple(base + side * su * width / 2.0 + up * sv * height / 2.0))
        self.solid(corners, role)


def flight(placed, risers, rule, width, nosing, base, rail_side, finish_top):
    """One flight of `risers` risers starting at local height `base`; its last riser arrives at the floor or landing above."""
    rise, going = rule["rise"], rule["going"]
    treads = risers - 1 if finish_top else risers
    for index in range(risers):
        z = base + index * rise
        placed.box((index * going, 0.0, z), (index * going + RISER, width, z + rise - TREAD), "paint")
        if index < treads:
            placed.box((index * going - nosing, 0.0, z + rise - TREAD), ((index + 1) * going + RISER, width, z + rise), "tread")
    length = risers * going if not finish_top else (risers - 1) * going
    top = base + risers * rise
    outline_low = max(-nosing, length - (top - base - STRING_BELOW) * going / rise)
    outline = [(-nosing - 0.02, base), (-nosing - 0.02, base + rise + STRING_ABOVE), (length + RISER, top + STRING_ABOVE),
               (length + RISER, top - STRING_BELOW), (outline_low, base)]
    for y0, y1 in ((-STRING, 0.0), (width, width + STRING)):
        placed.plate(outline, y0, y1, "paint")
    y = -STRING / 2.0 if rail_side == "right" else width + STRING / 2.0
    return {"length": length, "top": top, "rail_y": y}


def balustrade(placed, start, end, rail_height, rise_line):
    """Newels at both ends, balusters closer than the 100 mm sphere rule, and the handrail above the pitch line."""
    (x0, y, z0), (x1, _, z1) = start, end
    placed.box((x0 - NEWEL / 2.0, y - NEWEL / 2.0, z0 - rise_line), (x0 + NEWEL / 2.0, y + NEWEL / 2.0, z0 + rail_height + 0.08), "rail")
    placed.box((x1 - NEWEL / 2.0, y - NEWEL / 2.0, z1 - rise_line), (x1 + NEWEL / 2.0, y + NEWEL / 2.0, z1 + rail_height + 0.08), "rail")
    placed.beam((x0, y, z0 + rail_height), (x1, y, z1 + rail_height), RAIL[0], RAIL[1], "rail")
    run = x1 - x0
    count = max(0, int((run - NEWEL) / (BALUSTER + BALUSTER_GAP)))
    for index in range(1, count + 1):
        x = x0 + NEWEL / 2.0 + index * (run - NEWEL) / (count + 1)
        z = z0 + (z1 - z0) * (x - x0) / run if run > 0 else z0
        placed.box((x - BALUSTER / 2.0, y - BALUSTER / 2.0, z - 0.02), (x + BALUSTER / 2.0, y + BALUSTER / 2.0, z + rail_height - RAIL[1] / 2.0), "rail")
    return count


def frame(location, heading):
    return Matrix.Translation(Vector(location)) @ Matrix.Rotation(math.radians(heading), 4, "Z")


def build(ctx, name, args, rule, counts, materials):
    builder = interior_mesh.Builder()
    width, nosing, rail_height = args["width"], args["nosing"], args["handrail_height"]
    rail_side = args["rail_side"]
    root = frame(args["location"], args["heading"])
    info = {"flights": [], "balusters": 0}
    base = 0.0
    turn = 90.0 if args["turn"] == "left" else -90.0
    placed = Placed(builder, root)
    lower = flight(placed, counts[0], rule, width, nosing, base, rail_side, len(counts) == 1)
    info["flights"].append({"risers": counts[0], "length": lower["length"]})
    start = (0.0, lower["rail_y"], rule["rise"] + base)
    end = (lower["length"], lower["rail_y"], lower["top"])
    info["balusters"] += balustrade(placed, start, end, rail_height, rule["rise"])
    if len(counts) == 2:
        landing_z = lower["top"]
        placed.box((lower["length"] + RISER, 0.0, landing_z - TREAD - 0.15), (lower["length"] + RISER + width, width, landing_z), "tread")
        outer_y = 0.0 if turn > 0 else width
        corner_x = lower["length"] + RISER + width
        placed.box((corner_x - NEWEL, outer_y - NEWEL / 2.0, 0.0), (corner_x, outer_y + NEWEL / 2.0, landing_z - TREAD - 0.15), "paint")
        if turn > 0:
            second = root @ Matrix.Translation(Vector((lower["length"] + RISER + width, width, 0.0))) @ Matrix.Rotation(math.radians(turn), 4, "Z")
        else:
            second = root @ Matrix.Translation(Vector((lower["length"] + RISER, 0.0, 0.0))) @ Matrix.Rotation(math.radians(turn), 4, "Z")
        upper_placed = Placed(builder, second)
        upper = flight(upper_placed, counts[1], rule, width, nosing, landing_z, rail_side, True)
        info["flights"].append({"risers": counts[1], "length": upper["length"]})
        info["balusters"] += balustrade(upper_placed, (0.0, upper["rail_y"], landing_z + rule["rise"]), (upper["length"], upper["rail_y"], upper["top"]),
                                        rail_height, rule["rise"])
        info["landing"] = round(landing_z, 4)
    obj = builder.to_object(ctx, name, [materials[role] for role in ROLES])
    interior_mesh.metre_uvs(obj.data)
    info["walking_line"] = walking_line(root, rule, counts, width, args["turn"])
    return obj, info


def walking_line(root, rule, counts, width, turn):
    """The line feet take: the middle of the flight, in plan, through the landing."""
    going = rule["going"]
    points = [Vector((0.0, width / 2.0, 0.0)), Vector((counts[0] * going + width / 2.0, width / 2.0, 0.0))]
    if len(counts) == 2:
        sign = 1.0 if turn == "left" else -1.0
        points.append(points[-1] + Vector((0.0, sign * (counts[1] * going + width / 2.0), 0.0)))
    return [[round(value, 4) for value in (root @ point)[:2]] for point in points]
