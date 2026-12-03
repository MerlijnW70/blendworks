import numpy

FACING = 0.9
OUTER_SKIN = 0.05
CLOSED = 0.6
SOLID = 0.5
SHORTEST_SHELF = 0.2
REACH = (0.3, 1.9)
EDGE_END = 0.12
EDGE_STEP = 0.3
SHELF_TOUCHES = 4.0
HAND_RADIUS = 0.1
TOE_ZONE = 0.15
TOE_AT = 0.04
TOE_RADIUS = 0.08
TOE_TOUCHES = 0.4
FRONT_TIE = 0.2
CASE_SOURCE = ("a case is a top whose ends are closed by side panels down to the floor (bookcase, cabinet, chest): it stands against a wall and is not "
               "carried or dragged, so its feet do not rub the floor; hands reach in over the front edges of the shelves and the top within reach, "
               "30-190 cm up (BS EN 14073 storage furniture heights; estimate of the reach), a few times a day; shoes scuff the plinth or the feet at "
               "the front while someone stands at the shelves; the back stays against the wall and is not touched")


def direction(axis, sign):
    vector = numpy.zeros(3)
    vector[axis] = sign
    return vector


def coverage(geometry, outward, below, span, height):
    centres, normals, areas = geometry
    facing = (normals @ outward > FACING) & (centres[:, 2] <= below)
    if not facing.any():
        return 0.0
    reach = centres[facing] @ outward
    outer = reach > reach.max() - OUTER_SKIN
    return float(areas[facing][outer].sum()) / max(span * height, 1e-9)


def shelves(found):
    return [level for level in found if level["fill"] >= SOLID and level["long"] >= SHORTEST_SHELF]


def enclosed(top, geometry, base):
    axis, short = top["long_axis"], 1 - top["long_axis"]
    span = float(top["high"][short] - top["low"][short])
    height = float(top["z"] - base)
    return all(coverage(geometry, direction(axis, sign), top["z"] + 0.01, span, height) >= CLOSED for sign in (-1.0, 1.0))


def front_of(top, geometry):
    centres = geometry[0]
    short = 1 - top["long_axis"]
    span = float(top["high"][top["long_axis"]] - top["low"][top["long_axis"]])
    height = float(top["z"] - centres[:, 2].min())
    closed = {sign: coverage(geometry, direction(short, sign), top["z"] + 0.01, span, height) for sign in (-1.0, 1.0)}
    if abs(closed[1.0] - closed[-1.0]) < FRONT_TIE:
        return direction(short, -1.0)
    return direction(short, min(closed, key=closed.get))


def along_edge(low, high, axis):
    first, last = float(low[axis]) + EDGE_END, float(high[axis]) - EDGE_END
    if last <= first:
        return [(first + last) / 2.0]
    count = int(numpy.floor((last - first) / EDGE_STEP)) + 1
    return list(numpy.linspace(first, last, count))


def shelf_edges(found, top, front, base):
    axis, short = top["long_axis"], 1 - top["long_axis"]
    up_front = front + numpy.array([0.0, 0.0, 1.0])
    up_front = up_front / numpy.linalg.norm(up_front)
    contacts = []
    for level in shelves(found):
        if not REACH[0] <= level["z"] - base <= REACH[1]:
            continue
        edge = level["high"][short] if front[short] > 0.0 else level["low"][short]
        steps = along_edge(level["low"], level["high"], axis)
        for step in steps:
            point = [0.0, 0.0, float(level["z"])]
            point[axis], point[short] = float(step), float(edge)
            contacts.append({"kind": "hand", "point": point, "radius": HAND_RADIUS, "per_day": SHELF_TOUCHES / len(steps), "facing": up_front.tolist()})
    return contacts


def toe_scuffs(top, geometry, front, base):
    centres, normals, _ = geometry
    axis, short = top["long_axis"], 1 - top["long_axis"]
    low = (normals @ front > FACING) & (centres[:, 2] - base < TOE_ZONE)
    if not low.any():
        return []
    reach = centres[low] @ front
    kicked = centres[low][reach > reach.max() - OUTER_SKIN]
    steps = along_edge(kicked.min(axis=0), kicked.max(axis=0), axis)
    edge = float((kicked @ front).max() * front[short])
    contacts = []
    for step in steps:
        point = [0.0, 0.0, base + TOE_AT]
        point[axis], point[short] = float(step), edge
        contacts.append({"kind": "heel", "point": point, "radius": TOE_RADIUS, "per_day": TOE_TOUCHES / len(steps), "facing": front.tolist()})
    return contacts


def case_contacts(found, top, geometry, base):
    front = front_of(top, geometry)
    return shelf_edges(found, top, front, base) + toe_scuffs(top, geometry, front, base)
