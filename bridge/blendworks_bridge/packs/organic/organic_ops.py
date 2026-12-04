import math

import numpy

from ...core.errors import bad_args
from .organic_records import ADD, CUT, DISPLACE, OP_RECORD, SHAPE_RECORD, SMOOTH, cone_row, ellipsoid_row, op_row
from .organic_surface import catmull_rom, lengths, profile

NEEDS = {
    "spike": ("at", "length", "base_radius"),
    "ridge": ("points", "height", "width"),
    "relief": ("points", "height", "width"),
    "groove": ("points", "depth", "width"),
    "socket": ("at", "radius", "depth"),
    "bulge": ("at", "radius", "amount"),
    "pinch": ("at", "radius", "amount"),
    "smooth": ("at", "radius"),
}
DEFAULT_BLEND = {"spike": 0.5, "ridge": 0.5, "relief": 0.4, "groove": 0.3, "socket": 0.3}
TIP_SHARE = 0.15
CREST_SHARE = 0.15
SPIKE_SINK = 0.5
BEND_STEP = 8.0
LEAST_SEGMENTS = 6
CURVE_SAMPLES_PER_WIDTH = 4.0
DEFAULT_SMOOTH_ROUNDS = 10
UP = numpy.array([0.0, 0.0, 1.0])
SIDE = numpy.array([1.0, 0.0, 0.0])


def unit(vector):
    vector = numpy.asarray(vector, dtype=float)
    size = numpy.linalg.norm(vector)
    if size < 1e-12:
        raise bad_args("a direction must not be zero")
    return vector / size


def across(direction, toward=None):
    for candidate in ([toward] if toward is not None else []) + [UP, SIDE]:
        candidate = numpy.asarray(candidate, dtype=float)
        side = candidate - direction * (candidate @ direction)
        if numpy.linalg.norm(side) > 1e-6:
            return side / numpy.linalg.norm(side)
    raise bad_args("bend_toward must not lie along the spike's direction")


def checked(index, op):
    missing = [name for name in NEEDS[op["kind"]] if name not in op]
    if missing:
        raise bad_args(f"operation {index} ({op['kind']}) needs {', '.join(missing)}")
    if op["kind"] in ("ridge", "relief", "groove") and len(op["points"]) < 2:
        raise bad_args(f"operation {index} ({op['kind']}) needs at least two points")


def peak(op, name):
    return op[name] * max(op.get(f"{name}_profile", [1.0]))


def width_of(op):
    return peak(op, "width")


def along_curve(op, name, along):
    return op[name] * profile(op.get(f"{name}_profile", [1.0]), along)


def side_of(op):
    return op.get("side", "outer")


def direction_of(op):
    return unit(op["along"]) if "along" in op else None


class Compiler:
    def __init__(self, envelope, step):
        self.envelope = envelope
        self.step = step
        self.ops = []
        self.shapes = []
        self.placed = []
        self.faces = []

    def anchor(self, op, point):
        point = numpy.asarray(point, dtype=float)
        if not op.get("on_surface", True):
            self.faces[-1]["off_surface"] = self.faces[-1].get("off_surface", 0) + 1
            return point, self.envelope.normal(point), None
        face = self.envelope.sides.anchor(point, side_of(op), direction_of(op))
        if face is None:
            return point, self.envelope.normal(point), None
        self.faces[-1][face.label] = self.faces[-1].get(face.label, 0) + 1
        return face.location, self.envelope.normal(face.location, face.normal), face.sheet

    def followed(self, op, points, anchors, anchor_normals, sheets):
        if not op.get("on_surface", True):
            return points, numpy.array([self.envelope.normal(point) for point in points])
        placed, normals = [], []
        for point in points:
            closest = int(numpy.argmin(numpy.linalg.norm(anchors - point, axis=1)))
            face = self.envelope.sides.follow(point, side_of(op), anchor_normals[closest], direction_of(op), sheets[closest])
            location, normal = (point, None) if face is None else (face.location, face.normal)
            placed.append(location)
            normals.append(self.envelope.normal(location, normal))
        return numpy.array(placed), numpy.array(normals)

    def shaped(self, mode, blend, rows, placed):
        self.ops.append(op_row(mode, blend, len(self.shapes), len(rows)))
        self.shapes.extend(rows)
        self.placed.append(placed)

    def spike(self, op):
        base, normal, _ = self.anchor(op, op["at"])
        direction = unit(op["direction"]) if "direction" in op else normal
        radius, tip = op["base_radius"], op.get("tip_radius", op["base_radius"] * TIP_SHARE)
        sink = radius * SPIKE_SINK
        start = base - direction * sink
        arc = max(sink + op["length"] - tip, tip)
        bend = math.radians(op.get("bend", 0.0))
        side = across(direction, op.get("bend_toward"))
        count = max(LEAST_SEGMENTS, int(math.ceil(abs(op.get("bend", 0.0)) / BEND_STEP)))
        points = []
        for k in range(count + 1):
            s = arc * k / count
            if abs(bend) < 1e-9:
                points.append(start + direction * s)
            else:
                curvature = bend / arc
                points.append(start + direction * math.sin(curvature * s) / curvature + side * (1.0 - math.cos(curvature * s)) / curvature)
        radii = numpy.linspace(radius, tip, count + 1)
        rows = [cone_row(points[k], points[k + 1], radii[k], radii[k + 1]) for k in range(count)]
        self.shaped(ADD, op.get("blend", radius * DEFAULT_BLEND["spike"]), rows, {"base": base, "tip": points[-1] + (points[-1] - points[-2]) / numpy.linalg.norm(points[-1] - points[-2]) * tip})

    def curve(self, op):
        width = width_of(op)
        spacing = min(width / CURVE_SAMPLES_PER_WIDTH, self.step)
        placed = [self.anchor(op, point) for point in op["points"]]
        anchors = numpy.array([point for point, _, _ in placed])
        dense, normals = self.followed(op, catmull_rom(anchors, spacing), anchors, numpy.array([normal for _, normal, _ in placed]), [sheet for _, _, sheet in placed])
        along = lengths(dense)
        widths = along_curve(op, "width", along)
        return dense, normals, along, widths

    def wall(self, op, mode, inner, outer, widths, dense, normals):
        lows, highs, radii = dense + normals * inner[:, None], dense + normals * outer[:, None], widths / 2.0
        rows = [cone_row(lows[k], highs[k], radii[k], radii[k]) for k in range(len(dense)) if outer[k] > inner[k]]
        rows += [cone_row(line[k], line[k + 1], radii[k], radii[k + 1]) for line in (lows, highs) for k in range(len(dense) - 1)]
        blend = op.get("blend", width_of(op) * DEFAULT_BLEND[op["kind"]])
        self.shaped(mode, blend, rows, {"start": dense[0], "end": dense[-1], "samples": len(dense)})

    def relief(self, op):
        dense, normals, along, widths = self.curve(op)
        top = along_curve(op, "height", along) - widths / 2.0
        self.wall(op, ADD, numpy.minimum(top, 0.0), top, widths, dense, normals)

    def groove(self, op):
        dense, normals, along, widths = self.curve(op)
        bottom = widths / 2.0 - along_curve(op, "depth", along)
        self.wall(op, CUT, bottom, numpy.maximum(bottom, 0.0), widths, dense, normals)

    def ridge(self, op):
        dense, normals, along, widths = self.curve(op)
        heights = along_curve(op, "height", along)
        crest = numpy.minimum(widths * CREST_SHARE, heights / 2.0)
        bases = dense - normals * (widths / 4.0)[:, None]
        tops = dense + normals * (heights - crest)[:, None]
        rows = [cone_row(bases[k], tops[k], widths[k] / 2.0, crest[k]) for k in range(len(dense))]
        rows += [cone_row(tops[k], tops[k + 1], crest[k], crest[k + 1]) for k in range(len(dense) - 1)]
        rows += [cone_row(bases[k], bases[k + 1], widths[k] / 2.0, widths[k + 1] / 2.0) for k in range(len(dense) - 1)]
        self.shaped(ADD, op.get("blend", width_of(op) * DEFAULT_BLEND["ridge"]), rows, {"start": dense[0], "end": dense[-1], "samples": len(dense)})

    def socket(self, op):
        centre, normal, _ = self.anchor(op, op["at"])
        side = across(normal, op.get("orient"))
        radii = op.get("radii", [op["radius"], op["radius"]])
        row = ellipsoid_row(centre, normal, side, [op["depth"], radii[0], radii[1]])
        self.shaped(CUT, op.get("blend", op["radius"] * DEFAULT_BLEND["socket"]), [row], {"centre": centre})

    def displace(self, op, sign):
        centre, _, _ = self.anchor(op, op["at"])
        self.ops.append(op_row(DISPLACE, 0.0, centre=centre, radius=op["radius"], amount=sign * op["amount"]))
        self.placed.append({"centre": centre})

    def smooth(self, op):
        centre, _, _ = self.anchor(op, op["at"])
        self.ops.append(op_row(SMOOTH, 0.0, centre=centre, radius=op["radius"], rounds=op.get("strength", DEFAULT_SMOOTH_ROUNDS)))
        self.placed.append({"centre": centre})

    def add(self, index, op):
        checked(index, op)
        self.faces.append({})
        kind = op["kind"]
        if kind in ("bulge", "pinch"):
            self.displace(op, 1.0 if kind == "bulge" else -1.0)
        else:
            getattr(self, kind)(op)


def compiled(envelope, step, operations):
    compiler = Compiler(envelope, step)
    for index, op in enumerate(operations):
        compiler.add(index, op)
    ops = numpy.array(compiler.ops, dtype=numpy.float64).reshape(-1, OP_RECORD)
    shapes = numpy.array(compiler.shapes, dtype=numpy.float64).reshape(-1, SHAPE_RECORD)
    return ops, shapes, compiler.placed, compiler.faces
