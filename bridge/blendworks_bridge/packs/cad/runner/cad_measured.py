import math

import cadquery as cq

PLANES = ("XZ", "XY", "YZ")
SECTION_POINTS = 48
LEAST_SECTION = 0.001
SAME_POINT = 1e-7


class MeasurementError(Exception):
    pass


def deduplicated(points, closed):
    out = []
    for point in points:
        if not out or math.dist(point, out[-1]) > SAME_POINT:
            out.append(point)
    if closed and len(out) > 2 and math.dist(out[0], out[-1]) <= SAME_POINT:
        out.pop()
    return out


def clipped(points, level, keep_above):
    def inside(point):
        return point[1] >= level if keep_above else point[1] <= level

    out = []
    for index, current in enumerate(points):
        previous = points[index - 1]
        if inside(current) != inside(previous):
            share = (level - previous[1]) / (current[1] - previous[1])
            out.append((previous[0] + share * (current[0] - previous[0]), level))
        if inside(current):
            out.append(current)
    return out


def banded(points, above, below):
    if above is not None:
        points = clipped(points, above, True)
    if below is not None:
        points = clipped(points, below, False)
    if len(points) < 3:
        raise MeasurementError(f"no outline is left between {above} and {below} m")
    return points


def plane_of(name):
    if name not in PLANES:
        raise MeasurementError(f"plane must be one of {', '.join(PLANES)}, got {name!r}")
    return cq.Plane.named(name)


def closed_wire(vectors, smooth):
    if smooth:
        return cq.Wire.assembleEdges([cq.Edge.makeSpline(vectors, periodic=True)])
    return cq.Wire.makePolygon(vectors, close=True)


def superellipse(section, squareness, count=SECTION_POINTS):
    cx, cy = section["centre"]
    a, b = section["width"] / 2.0, section["depth"] / 2.0
    exponent = 2.0 / squareness
    points = []
    for index in range(count):
        angle = 2.0 * math.pi * index / count
        c, s = math.cos(angle), math.sin(angle)
        points.append(cq.Vector(cx + a * math.copysign(abs(c) ** exponent, c), cy + b * math.copysign(abs(s) ** exponent, s), section["z"]))
    return points


class MeasuredResult(dict):
    def __init__(self, name, result):
        super().__init__(result)
        self.name = name

    def __missing__(self, key):
        held = ", ".join(sorted(str(entry) for entry in self))
        raise MeasurementError(f"measurement {self.name!r} is a {self.get('kind')} measurement and holds no {key!r}; it holds {held}")


class Measured:
    def __init__(self, records):
        self.records = records
        self.assumed = []

    def assume(self, quantity, metres, low, high, reason):
        if not isinstance(quantity, str) or not isinstance(reason, str) or not reason.strip() or not low <= high:
            raise MeasurementError("assume(quantity, metres, low, high, reason) takes a name, a size in metres, its plausible range low <= high and why")
        entry = {"quantity": quantity, "metres": float(metres), "range_m": [float(low), float(high)], "reason": reason}
        if not low <= metres <= high:
            entry["outside_range"] = True
        self.assumed.append(entry)
        return float(metres)

    def names(self):
        return sorted(self.records)

    def record(self, name):
        if name not in self.records:
            given = ", ".join(self.names()) or "none"
            raise MeasurementError(f"no measurement named {name!r}; cad_build measurements gave: {given}")
        return self.records[name]

    def data(self, name):
        record = self.record(name)
        return MeasuredResult(name, {**record["result"], "kind": record["kind"]})

    def result(self, name, key, kinds):
        record = self.record(name)
        if record["kind"] not in kinds or key not in record["result"]:
            raise MeasurementError(f"measurement {name!r} is a {record['kind']} measurement and holds no {key}; that needs a {' or '.join(kinds)} measurement")
        return record["result"][key]

    def points(self, name, above=None, below=None):
        record = self.record(name)
        if record["kind"] == "sawn":
            points = [tuple(point) for point in record["result"]["extrude_outline"]["outline"]]
        else:
            points = [tuple(point) for point in self.result(name, "outline", ("outline",))]
        return banded(points, above, below) if above is not None or below is not None else points

    def extent_at(self, name, height):
        points = self.points(name)
        crossings = []
        for index, (x1, z1) in enumerate(points):
            x0, z0 = points[index - 1]
            if (z0 <= height) != (z1 <= height):
                crossings.append(x0 + (height - z0) / (z1 - z0) * (x1 - x0))
        return (min(crossings), max(crossings)) if crossings else None

    def extents(self, name, heights):
        return [self.extent_at(name, float(height)) for height in heights]

    def outline(self, name, plane="XZ", smooth=False, above=None, below=None):
        frame = plane_of(plane)
        points = deduplicated(self.points(name, above, below), True)
        return closed_wire([frame.toWorldCoords(point) for point in points], smooth)

    def extruded(self, name, depth, plane="XZ", smooth=False, above=None, below=None):
        if depth <= 0:
            raise MeasurementError("depth must be more than 0 metres")
        frame = plane_of(plane)
        face = cq.Face.makeFromWires(self.outline(name, plane, smooth, above, below))
        solid = cq.Solid.extrudeLinear(face, frame.zDir * depth)
        return solid.translate(frame.zDir * (-depth / 2.0))

    def profile(self, name):
        lathe = self.result(name, "lathe", ("outline", "turned"))
        points = deduplicated([tuple(point) for point in lathe["profile"]], True)
        return cq.Wire.makePolygon([cq.Vector(r, 0.0, z) for r, z in points], close=True)

    def revolved(self, name):
        face = cq.Face.makeFromWires(self.profile(name))
        return cq.Solid.revolve(face, 360.0, cq.Vector(0, 0, 0), cq.Vector(0, 0, 1))

    def section_records(self, name):
        record = self.record(name)
        if "sections" in record["result"]:
            return record["result"]["sections"]
        stations = self.result(name, "stations", ("outline",))
        return [{"z": row[0], "centre": [(row[1] + row[2]) / 2.0, 0.0], "width": row[2] - row[1], "depth": row[2] - row[1]} for row in stations]

    def sections(self, name, squareness=2.0):
        if not 1.0 <= squareness <= 10.0:
            raise MeasurementError("squareness runs from 1 (a diamond) through 2 (an ellipse) to 10 (nearly a rectangle)")
        chosen = [s for s in self.section_records(name) if s["width"] >= LEAST_SECTION and s["depth"] >= LEAST_SECTION]
        if len(chosen) < 2:
            raise MeasurementError(f"measurement {name!r} has fewer than two sections wider than 1 mm")
        return [closed_wire(superellipse(section, squareness), True) for section in chosen]

    def lofted(self, name, squareness=2.0):
        return cq.Solid.makeLoft(self.sections(name, squareness), False)

    def path(self, name, smooth=True):
        record = self.record(name)
        if record["kind"] == "bent":
            points = [cq.Vector(*point) for point in deduplicated([tuple(p) for p in record["result"]["sweep"]["waypoints"]], False)]
        else:
            points = [cq.Vector((s["centre"][0]), s["centre"][1], s["z"]) for s in self.section_records(name)]
        if len(points) < 2:
            raise MeasurementError(f"measurement {name!r} has no path of two or more points")
        if smooth and len(points) > 2:
            return cq.Wire.assembleEdges([cq.Edge.makeSpline(points)])
        return cq.Wire.makePolygon(points)

    def swept(self, name, radius, smooth=True):
        if radius <= 0:
            raise MeasurementError("radius must be more than 0 metres")
        path = self.path(name, smooth)
        start = path.startPoint()
        tangent = path.tangentAt(0.0).normalized()
        side = cq.Vector(0, 0, 1) if abs(tangent.z) < 0.9 else cq.Vector(1, 0, 0)
        plane = cq.Plane(origin=start, xDir=side.cross(tangent).normalized(), normal=tangent)
        return cq.Workplane(plane).circle(radius).sweep(cq.Workplane().add(path), transition="round").val()
