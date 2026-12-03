import numpy

from .wood_contacts_case import case_contacts, enclosed, shelves

UP_FACING = 0.8
LEVEL_GAP = 0.03
SOLID_TOP = 0.5
SEAT_BAND = (0.25, 0.65)
TABLE_BAND = (0.25, 1.1)
SEAT_DEPTH = 0.55
BENCH_DEPTH = 0.45
LONG_TOP = 0.8
LOW_EDGE_IN = 0.0
LOW_HAND = {"radius": 0.05, "per_day": 1.0, "spacing": 0.4, "facing": None}
DINING_HAND = {"radius": 0.18, "per_day": 8.0, "spacing": 0.45, "facing": [0.0, 0.0, 1.0]}
SET_DOWN = {"inset": 0.08, "spacing": 0.2, "radius": 0.15, "per_day": 5.0}
LEAST_TOP = 0.35
HEEL_BELOW_SEAT = 0.1
LOWEST_RAIL = 0.06
ON_FLOOR = 0.02
EDGE_IN = 0.12
USE_SOURCE = ("when no contacts are given they follow the piece's form, the way it is used: a solid top 25-65 cm up and at most 55 cm deep is sat on "
              "(clothing); a solid top deeper than that, or 65-110 cm up, is a table and takes hands at its long edges; the highest rail of a seat's back takes "
              "hands, rails at least 10 cm under a seat take heels, a piece without a seat or table top is carried by its top ends, and the feet of a piece "
              "standing on the floor rub it (seat, table and footrest heights after BS EN 1335 and BS EN 527 ranges; touches per day are estimates); a case (sides "
              "closing a top's ends, as a bookcase or cabinet) is used by its function: hands at its shelves' front edges, shoes at its plinth, nothing "
              "at its back, and it is not dragged over the floor; a long top deeper than a bench seat (38-45 cm, Neufert, Architects' Data) is a "
              "table even when low, as a coffee table 50-70 cm deep; on a low table hands only grip its long edges, all round the arris, to move it or rise, and on any table "
              "things are set down and slid over the whole top")


def faces_of(parts):
    centres, normals, areas = [], [], []
    for obj in parts:
        matrix = obj.matrix_world
        turn = matrix.to_3x3().inverted().transposed()
        for polygon in obj.data.polygons:
            centres.append(tuple(matrix @ polygon.center))
            normal = turn @ polygon.normal
            normals.append(tuple(normal.normalized()) if normal.length > 0.0 else (0.0, 0.0, 0.0))
            areas.append(polygon.area * abs(matrix.determinant()) ** (2.0 / 3.0))
    return numpy.array(centres).reshape(-1, 3), numpy.array(normals).reshape(-1, 3), numpy.array(areas)


def level_groups(heights):
    order = numpy.argsort(heights)
    groups, current = [], [order[0]]
    for previous, index in zip(order[:-1], order[1:]):
        if heights[index] - heights[previous] > LEVEL_GAP:
            groups.append(current)
            current = []
        current.append(index)
    return groups + [current]


def levels(centres, normals, areas, floor_z):
    up = numpy.nonzero(normals[:, 2] > UP_FACING)[0]
    if not len(up):
        return []
    found = []
    for group in level_groups(centres[up, 2]):
        chosen = up[group]
        height = float(numpy.average(centres[chosen, 2], weights=areas[chosen] + 1e-12)) - floor_z
        low, high = centres[chosen].min(axis=0), centres[chosen].max(axis=0)
        span = high - low
        footprint = max(float(span[0] * span[1]), 1e-6)
        found.append({"height": height, "z": float(centres[chosen][:, 2].max()), "low": low, "high": high, "area": float(areas[chosen].sum()),
                      "fill": float(areas[chosen].sum()) / footprint, "long": float(max(span[:2])), "short": float(min(span[:2])),
                      "long_axis": 0 if span[0] >= span[1] else 1})
    return found


def solid_top(found):
    tops = [level for level in found if level["fill"] >= SOLID_TOP and level["long"] >= LEAST_TOP * 0.5]
    return max(tops, key=lambda level: level["area"]) if tops else None


def spaced(low, high, spacing):
    span = high - low
    count = max(1, int(span // spacing) + 1)
    middle = (low + high) / 2.0
    return [float(middle + (k - (count - 1) / 2.0) * spacing) for k in range(count)]


def table_edges(top):
    long_axis, short = top["long_axis"], 1 - top["long_axis"]
    low = top["height"] <= SEAT_BAND[1]
    inset, hand = (LOW_EDGE_IN, LOW_HAND) if low else (EDGE_IN, DINING_HAND)
    contacts = []
    for edge in (top["low"][short] + inset, top["high"][short] - inset):
        for step in spaced(top["low"][long_axis] + hand["spacing"] / 2.0, top["high"][long_axis] - hand["spacing"] / 2.0, hand["spacing"]):
            point = [0.0, 0.0, top["z"]]
            point[long_axis], point[short] = step, float(edge)
            contact = {"kind": "hand", "point": point, "radius": hand["radius"], "per_day": hand["per_day"]}
            if hand["facing"] is not None:
                contact["facing"] = hand["facing"]
            contacts.append(contact)
    return contacts + set_down(top)


def set_down(top):
    places = [[x, y] for x in spaced(top["low"][0] + SET_DOWN["inset"], top["high"][0] - SET_DOWN["inset"], SET_DOWN["spacing"])
              for y in spaced(top["low"][1] + SET_DOWN["inset"], top["high"][1] - SET_DOWN["inset"], SET_DOWN["spacing"])]
    return [{"kind": "object", "point": [x, y, top["z"]], "radius": SET_DOWN["radius"], "per_day": SET_DOWN["per_day"] / len(places), "facing": [0.0, 0.0, 1.0]}
            for x, y in places]


def sitting(top):
    centre = (top["low"] + top["high"]) / 2.0
    if top["long"] > 1.0:
        axis = top["long_axis"]
        steps = numpy.arange(top["low"][axis] + 0.25, top["high"][axis] - 0.2 + 1e-9, 0.5)
        return [{"kind": "body", "point": [float(s) if k == axis else float(centre[k]) for k in range(2)] + [top["z"]], "radius": 0.18, "per_day": 3.0,
                 "facing": [0.0, 0.0, 1.0]} for s in steps]
    return [{"kind": "body", "point": [float(centre[0]), float(centre[1]), top["z"]], "radius": max(0.1, top["long"] * 0.35), "per_day": 6.0, "facing": [0.0, 0.0, 1.0]}]


def held_ends(centres, floor_z):
    height = centres[:, 2] - floor_z
    top = centres[height > height.max() - 0.03]
    low, high = top.min(axis=0), top.max(axis=0)
    axis = 0 if high[0] - low[0] >= high[1] - low[1] else 1
    middle = (low + high) / 2.0
    ends = []
    for end in (low[axis], high[axis]):
        point = middle.copy()
        point[axis] = end
        ends.append({"kind": "hand", "point": point.tolist(), "radius": 0.08, "per_day": 2.0})
    return ends


def back_top(centres, floor_z, seat):
    height = centres[:, 2] - floor_z
    if height.max() < seat["height"] + 0.2:
        return []
    top = centres[height > height.max() - 0.04]
    return [{"kind": "hand", "point": ((top.min(axis=0) + top.max(axis=0)) / 2.0).tolist(), "radius": 0.08, "per_day": 4.0}]


def heel_rails(found, seat):
    rails = [level for level in found if LOWEST_RAIL <= level["height"] <= seat["height"] - HEEL_BELOW_SEAT]
    if not rails:
        return []
    low = numpy.min([level["low"] for level in rails], axis=0)
    high = numpy.max([level["high"] for level in rails], axis=0)
    return [{"kind": "heel", "point": ((low + high) / 2.0).tolist(), "radius": 0.15, "per_day": 3.0, "facing": [0.0, 0.0, 1.0]}]


def inferred_contacts(parts, floor_z):
    centres, normals, areas = faces_of(parts)
    if not len(centres):
        return []
    standing = abs(floor_z) <= ON_FLOOR
    base = 0.0 if standing else floor_z
    found = levels(centres, normals, areas, base)
    top = solid_top(found)
    if standing and top is not None and enclosed(top, (centres, normals, areas), base) and (top["height"] > SEAT_BAND[1] or len(shelves(found)) > 1):
        return case_contacts(found, top, (centres, normals, areas), base)
    floor = [{"kind": "floor", "radius": 0.012, "per_day": 6.0}] if standing else []
    if top is None:
        return (held_ends(centres, base) if standing else []) + floor
    long_table = top["long"] >= LONG_TOP and top["short"] > BENCH_DEPTH
    if (top["short"] > SEAT_DEPTH or long_table) and TABLE_BAND[0] <= top["height"] <= TABLE_BAND[1]:
        return table_edges(top) + floor
    if SEAT_BAND[0] <= top["height"] <= SEAT_BAND[1]:
        return sitting(top) + back_top(centres, base, top) + heel_rails(found, top) + floor
    if top["height"] <= TABLE_BAND[1] and top["short"] >= LEAST_TOP:
        return table_edges(top) + floor
    return (held_ends(centres, base) if standing else []) + floor
