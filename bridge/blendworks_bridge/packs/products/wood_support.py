import json
import math

import numpy

from ..materials.timber_species import SPECIES

FLOOR_TOUCH = 0.001
ROCK_REACH = 0.01
LEAST_REST = 1e-4
FOOT_DOWN = math.cos(math.radians(30.0))
FOOT_REACH = 0.006
FOOT_LEVEL = 0.0005
STEEL = 7850.0
FIBRE = 600.0
SUPPORT_SOURCE = ("a piece stands while the centre of mass of all its parts lies over the convex hull of its floor contacts (statics), counting feet up to 10 mm clear of the floor that it rocks onto; a foot stands on a face when "
                  "its lowest face lies on the floor within 0.5 mm, otherwise it bears on an edge; a part rests on another when at least 1 cm2 of its "
                  "underside lies on it; densities from the species table, steel 7850 kg/m3, fibre 600 kg/m3")


def density(obj):
    text = obj.get("wood_frame")
    if not text:
        return STEEL
    frame = json.loads(text)
    if frame.get("hardware"):
        return STEEL
    if frame.get("textile"):
        return FIBRE
    entry = SPECIES.get(frame.get("species"))
    return float(entry.density) if entry is not None else FIBRE


def floor_of(surfaces):
    return min(float(surface.low[2]) for surface in surfaces.values())


def floor_parts(surfaces, floor, reach=FLOOR_TOUCH):
    return sorted(name for name, surface in surfaces.items() if surface.low[2] <= floor + reach)


def foot_points(surface):
    return surface.points[surface.points[:, 2] <= surface.low[2] + FLOOR_TOUCH]


def resting_on(pairs):
    rests = {}
    for (a, b), found in pairs.items():
        for upper, lower in ((a, b), (b, a)):
            if found["rests"].get(upper, 0.0) >= LEAST_REST:
                rests.setdefault(upper, set()).add(lower)
    return rests


def adjacency(names, links):
    linked = {name: set() for name in names}
    for a, b in links:
        if a in linked and b in linked:
            linked[a].add(b)
            linked[b].add(a)
    return linked


def load_path(names, links, rests, standing):
    fixed = adjacency(names, links)
    supported, how = set(standing), {name: "floor" for name in standing}
    changed = True
    while changed:
        changed = False
        for name in sorted(set(names) - supported):
            by_joint = sorted(fixed[name] & supported)
            by_rest = sorted(rests.get(name, set()) & supported)
            if by_joint or by_rest:
                supported.add(name)
                how[name] = "joined" if by_joint else "resting"
                changed = True
    loose = sorted(set(names) - supported)
    resting = [{"part": name, "on": sorted(rests.get(name, set()))} for name in sorted(names) if not fixed[name] and how.get(name) == "resting"]
    return {"held_by_nothing": loose, "only_resting": resting, "pieces": pieces(names, fixed, rests)}


def pieces(names, fixed, rests):
    linked = {name: set(fixed[name]) | rests.get(name, set()) for name in names}
    for name, lower in rests.items():
        for other in lower:
            if other in linked:
                linked[other].add(name)
    seen, groups = set(), []
    for name in sorted(names):
        if name in seen:
            continue
        group, stack = set(), [name]
        while stack:
            current = stack.pop()
            if current in group:
                continue
            group.add(current)
            stack.extend(linked.get(current, set()) - group)
        seen |= group
        groups.append(sorted(group))
    return groups


def hull(points):
    points = sorted(set(map(tuple, numpy.round(points, 6))))
    if len(points) < 3:
        return points

    def turn(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for point in points:
        while len(lower) >= 2 and turn(lower[-2], lower[-1], point) <= 0:
            lower.pop()
        lower.append(point)
    for point in reversed(points):
        while len(upper) >= 2 and turn(upper[-2], upper[-1], point) <= 0:
            upper.pop()
        upper.append(point)
    return lower[:-1] + upper[:-1]


def segment_distance(point, a, b):
    a, b, point = numpy.asarray(a), numpy.asarray(b), numpy.asarray(point)
    span = b - a
    t = 0.0 if not span.any() else float(numpy.clip((point - a) @ span / (span @ span), 0.0, 1.0))
    return float(numpy.linalg.norm(point - (a + span * t)))


def margin(point, polygon):
    if not polygon:
        return -math.inf
    edges = list(zip(polygon, polygon[1:] + polygon[:1])) if len(polygon) > 1 else [(polygon[0], polygon[0])]
    distance = min(segment_distance(point, a, b) for a, b in edges)
    if len(polygon) < 3:
        return -distance
    inside = all((b[0] - a[0]) * (point[1] - a[1]) - (b[1] - a[1]) * (point[0] - a[0]) >= 0.0 for a, b in edges)
    return distance if inside else -distance


def foot_rise(surface, floor):
    down = (surface.normals[:, 2] < -FOOT_DOWN) & (surface.corner_low[:, 2] <= floor + FOOT_REACH) & (surface.areas > 0.0)
    if not down.any():
        return None
    normal = (surface.normals[down] * surface.areas[down][:, None]).sum(axis=0)
    normal = normal / max(numpy.linalg.norm(normal), 1e-12)
    across = numpy.linalg.norm(normal[:2])
    if across < 1e-9:
        return 0.0
    toward = normal[:2] / across
    reach = surface.corners[down][:, :, :2].reshape(-1, 2) @ toward
    return float((reach.max() - reach.min()) * across / max(-normal[2], 1e-9))


def stability(objects, surfaces, standing, floor):
    masses, centres = [], []
    for name, surface in surfaces.items():
        volume, centre = surface.volume_and_centre()
        masses.append(volume * density(objects[name]))
        centres.append(centre)
    masses = numpy.asarray(masses)
    centre = (numpy.asarray(centres) * masses[:, None]).sum(axis=0) / max(masses.sum(), 1e-12)
    feet = floor_parts(surfaces, floor, ROCK_REACH)
    contacts = numpy.concatenate([foot_points(surfaces[name])[:, :2] for name in feet])
    polygon = hull(contacts)
    rocking = [{"part": name, "clear": round(float(surfaces[name].low[2] - floor), 5)} for name in feet if name not in standing]
    edges = []
    for name in standing:
        rise = foot_rise(surfaces[name], floor)
        if rise is not None and rise > FOOT_LEVEL:
            edges.append({"part": name, "rise": round(rise, 5)})
    edge = margin(centre[:2], polygon)
    return {"stands": bool(edge > 0.0), "margin": round(edge, 5) if math.isfinite(edge) else None, "centre_of_mass": [round(float(v), 4) for v in centre],
            "mass": round(float(masses.sum()), 3), "support": [[round(x, 4), round(y, 4)] for x, y in polygon], "edge_feet": edges, "rocking": rocking, "source": SUPPORT_SOURCE}
