import math
from dataclasses import dataclass

import numpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from ....core.errors import bad_args
from ..wood_grain import transported_frames
from ..carving_common.joints import JOINT_CLEARANCE, Region, too_near
from .ground import prism
from .limits import DEPTH_SHARE, MOST_DEPTH

FACES = ("top", "bottom", "front", "back", "start", "end")
FLAT_ANGLE = math.radians(2.0)
FLAT_TOLERANCE = 0.0002
SAMPLE_SPACING = 0.004
INNER_SAMPLES = 15
PROBE_INSET = 0.0003


@dataclass
class Face:
    name: str
    origin: numpy.ndarray
    axes: numpy.ndarray
    thickness: float

    def to_local(self, points):
        points = numpy.asarray(points, dtype=float).reshape(-1, 3)
        return self.origin[None, :] + points @ self.axes.T

    def to_face(self, points):
        points = numpy.asarray(points, dtype=float).reshape(-1, 3)
        return (points - self.origin[None, :]) @ self.axes


def nominal_axes(obj, frame, name):
    path = numpy.asarray(frame["path"], dtype=float)
    tangent, side, normal = transported_frames([path[0], path[-1]], frame["up"])[0]
    world = numpy.array(obj.matrix_world.to_3x3())
    facing = 1.0 if float((world @ side)[1]) < float((world @ -side)[1]) else -1.0
    out = {"top": (normal, tangent), "bottom": (-normal, tangent), "front": (side * facing, tangent), "back": (-side * facing, tangent),
           "start": (-tangent, -side), "end": (tangent, side)}[name]
    middle = (path[0] + path[-1]) / 2.0
    return middle, numpy.asarray(out[0], dtype=float), numpy.asarray(out[1], dtype=float)


def mesh_tree(obj):
    mesh = obj.data
    return BVHTree.FromPolygons([vertex.co for vertex in mesh.vertices], [tuple(polygon.vertices) for polygon in mesh.polygons])


def cast(tree, origin, normal, xs, reach):
    hits = []
    for point in xs:
        start = Vector(origin + point + normal * reach)
        location, hit_normal, _, distance = tree.ray_cast(start, Vector(-normal), reach * 3.0)
        if location is None:
            hits.append(None)
            continue
        through, _, _, _ = tree.ray_cast(location - Vector(normal) * 1e-6, Vector(-normal), reach * 3.0)
        hits.append((numpy.array(location), numpy.array(hit_normal), None if through is None else float((location - through).length)))
    return hits


def on_face(points, along, across):
    return numpy.array([along * x + across * y for x, y in points])


def face_of(obj, frame, name, field):
    middle, normal, along = nominal_axes(obj, frame, name)
    across = numpy.cross(normal, along)
    tree = mesh_tree(obj)
    reach = float(max(obj.dimensions)) / max(min(obj.matrix_world.to_scale()), 1e-9) + 1.0
    inner = field.inner_samples(INNER_SAMPLES)
    rim = field.boundary_samples(SAMPLE_SPACING)
    hits_inner = cast(tree, middle, normal, on_face(inner, along, across), reach)
    hits_rim = cast(tree, middle, normal, on_face(rim, along, across), reach)
    found = numpy.array([hit[0] for hit in hits_inner + hits_rim if hit is not None]).reshape(-1, 3)
    if len(found) < 3:
        raise bad_args(f"the field misses the {name} face; give it in the face's coordinates, x along the grain and y across from the middle")
    centre = found.mean(axis=0)
    _, _, rows = numpy.linalg.svd(found - centre)
    fitted = rows[2] if float(rows[2] @ normal) > 0.0 else -rows[2]
    along = along - (along @ fitted) * fitted
    along = along / numpy.linalg.norm(along)
    axes = numpy.column_stack([along, numpy.cross(fitted, along), fitted])
    origin = middle + fitted * float((centre - middle) @ fitted)
    through = [hit[2] for hit in hits_inner + hits_rim if hit is not None and hit[2] is not None]
    face = Face(name, origin, axes, min(through) if through else 0.0)
    return face, (inner, hits_inner), (rim, hits_rim)


def flat_problem(face, inner, rim):
    name, fitted = face.name, face.axes[:, 2]
    for point, hit in list(zip(*rim)) + list(zip(*inner)):
        if hit is None:
            raise bad_args(f"the field runs past the {name} face's outline at [{point[0]:.3f}, {point[1]:.3f}] m; keep it on the face")
    points, hits = inner
    plane = numpy.array([hit[0] for hit in hits])
    middle = plane.mean(axis=0)
    _, _, rows = numpy.linalg.svd(plane - middle)
    normal = rows[2] if float(rows[2] @ fitted) > 0.0 else -rows[2]
    for (where, outline), (samples, found) in ((("under the field", False), inner), (("at the field's edge", True), rim)):
        for point, (location, hit_normal, _) in zip(samples, found):
            off = abs(float((location - middle) @ normal))
            tilt = math.acos(max(-1.0, min(1.0, float(hit_normal @ normal))))
            if off <= FLAT_TOLERANCE and tilt <= FLAT_ANGLE:
                continue
            if outline:
                raise bad_args(f"the field runs past the flat of the {name} face at [{point[0]:.3f}, {point[1]:.3f}] m, onto its rounded edge or outline; keep it on the flat face")
            raise bad_args(f"the {name} face is not flat {where}: it departs {off * 1000:.2f} mm and {math.degrees(tilt):.1f} degrees from a plane at "
                           f"[{point[0]:.3f}, {point[1]:.3f}] m; a turned, bent or carved face cannot take a relief panel")


def depth_problem(face, depth):
    if depth > MOST_DEPTH:
        raise bad_args(f"a {depth * 1000:.1f} mm ground is deeper than the {MOST_DEPTH * 1000:.0f} mm relief carving limit; "
                       f"carve at most {MOST_DEPTH * 1000:.0f} mm deep")
    if depth > DEPTH_SHARE * face.thickness + 1e-12:
        raise bad_args(f"a {depth * 1000:.1f} mm ground is more than {DEPTH_SHARE * 100:.0f}% of the {face.thickness * 1000:.1f} mm the part is thick under the panel; "
                       f"carve at most {DEPTH_SHARE * face.thickness * 1000:.1f} mm deep")


def joint_problem(obj, face, field, depth):
    near = too_near(obj, [Region(face.origin, face.axes.T, field.outline(), -depth, 0.0)])
    if near is not None:
        _, what, width = near
        raise bad_args(f"the panel reaches {what}: it comes within {width * 1000:.1f} mm of the socket, mortise or tenon; keep the field "
                       f"{JOINT_CLEARANCE * 1000:.0f} mm clear of it")


def probe_problem(obj, face, field, depth, draft):
    verts, faces, _ = prism(field.shrunk(PROBE_INSET), depth - 2.0 * PROBE_INSET, draft, 0.0)
    verts = verts.copy()
    verts[:, 2] = numpy.where(verts[:, 2] > 0.0, -PROBE_INSET, verts[:, 2] - PROBE_INSET)
    probe = BVHTree.FromPolygons([Vector(point) for point in face.to_local(verts)], faces)
    if mesh_tree(obj).overlap(probe):
        raise bad_args(f"something is already cut into the {face.name} face inside the field; carve the panel where the wood is whole")
