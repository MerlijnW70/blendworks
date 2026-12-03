import numpy

from ..materials.timber import ABRASION_ATTRIBUTE, DUST_ATTRIBUTE, FINISH_AGE_ATTRIBUTE, GRIME_ATTRIBUTE, PATINA_ATTRIBUTE, SCUFF_ATTRIBUTE
from .prop_build import WEAR_ATTRIBUTE
from .wood_grain import new_frame, store_frame, write_grain
from .wood_use import aged, finish_age, obstacles, unit_rows

LONG_GRAIN_CUTS = {"seat": "flat_sawn", "top": "flat_sawn", "board": "flat_sawn", "panel": "flat_sawn", "back": "rift_sawn", "frame": "rift_sawn",
                   "slat": "flat_sawn", "handle": "riven", "dowel": "riven"}
YEARS = 30.0
LIGHT = {"direction": (0.4, -0.6, 0.7), "share": 0.3}
SEAT_FRONT = {"kind": "body", "radius": 0.1, "per_day": 6.0, "facing": (0.0, -0.35, 0.94)}
HANDLED = {"kind": "hand", "radius": 0.05, "per_day": 4.0}
GRIP_STEP = 0.05
THIGHS = (-0.1, 0.1)
THIGH_SOURCE = "thighs rest about 0.2 m apart across the seat front (Pheasant, Bodyspace, 1996: hip breadth 0.31-0.43 m)"
EDGE_HANDS = {"kind": "hand", "radius": 0.12, "per_day": 4.0, "facing": (0.0, 0.0, 1.0)}
FLOOR = {"kind": "floor", "radius": 0.012, "per_day": 4.0}


def world_points(obj):
    coordinates = numpy.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", coordinates)
    matrix = numpy.array(obj.matrix_world)
    return coordinates.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3]


def world_normals(obj):
    normals = numpy.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("normal", normals)
    return unit_rows(normals.reshape(-1, 3) @ numpy.array(obj.matrix_world.to_3x3()).T)


def stock_of(obj, species_name, role, seed):
    points = numpy.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", points)
    points = points.reshape(-1, 3)
    low, high = points.min(axis=0), points.max(axis=0)
    sizes = high - low
    order = numpy.argsort(sizes)[::-1]
    centre = (low + high) / 2.0
    along = numpy.zeros(3)
    along[order[0]] = sizes[order[0]] / 2.0
    up = numpy.zeros(3)
    up[order[2]] = 1.0
    frame = new_frame([centre - along, centre + along], up, species_name, LONG_GRAIN_CUTS.get(role, "rift_sawn"), float(sizes[order[1]]),
                      float(sizes[order[2]]), seed)
    frame["section"] = {"kind": "made", "width": float(sizes[order[1]]), "thickness": float(sizes[order[2]])}
    frame["finish"] = "oil"
    store_frame(obj, frame)
    write_grain(obj)
    return frame


def contacts_of(parts, objects):
    contacts = [dict(FLOOR)]
    for part in parts:
        base, _, kind = part.role.partition(":")
        points = world_points(objects[part.name])
        low, high = points.min(axis=0), points.max(axis=0)
        middle = (low + high) / 2.0
        if base == "seat":
            for thigh in THIGHS:
                contacts.append(dict(SEAT_FRONT, point=[float(middle[0] + thigh), float(low[1] + 0.01), float(high[2])]))
        if kind == "handled":
            span = high - low
            axis = int(numpy.argmax(span[:2]))
            steps = max(2, int(span[axis] / GRIP_STEP) + 1)
            for t in numpy.linspace(0.08, 0.92, steps):
                point = middle.copy()
                point[axis] = low[axis] + span[axis] * t
                top = points[numpy.argmin(numpy.linalg.norm(points[:, :2] - point[:2], axis=1))]
                contacts.append(dict(HANDLED, point=[float(top[0]), float(top[1]), float(high[2])]))
        if base == "top":
            for y in (low[1], high[1]):
                contacts.append(dict(EDGE_HANDS, point=[float(middle[0]), float(y), float(high[2])]))
    return contacts


def point_attribute(obj, name, values):
    mesh = obj.data
    attribute = mesh.attributes.get(name) or mesh.attributes.new(name, "FLOAT", "POINT")
    attribute.data.foreach_set("value", numpy.asarray(values, dtype=numpy.float32))


def aged_wood(parts, objects, species_of, seed, years=YEARS):
    contacts = contacts_of(parts, objects)
    floor_z = min(float(world_points(objects[part.name])[:, 2].min()) for part in parts)
    tree = obstacles([objects[part.name] for part in parts])
    report = {}
    for index, part in enumerate(parts):
        obj = objects[part.name]
        frame = stock_of(obj, species_of(part), part.role.partition(":")[0], seed * 100 + index)
        use = aged(world_points(obj), world_normals(obj), contacts, LIGHT, years, floor_z, frame["species"], frame["finish"], ([], []), tree)
        obj[FINISH_AGE_ATTRIBUTE] = finish_age(years)
        point_attribute(obj, WEAR_ATTRIBUTE, use.wear)
        for name in (GRIME_ATTRIBUTE, PATINA_ATTRIBUTE, ABRASION_ATTRIBUTE, SCUFF_ATTRIBUTE, DUST_ATTRIBUTE):
            point_attribute(obj, name, getattr(use, name))
        report[part.name] = {"species": frame["species"], "cut": frame["cut"], "wear": float(use.wear.max()), "grime": float(use.grime.max())}
    return report
