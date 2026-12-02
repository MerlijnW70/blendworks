"""Turns a prop plan into objects: parts under one root at the base centre, joints cut, wear weights and one UV atlas of near
isometric islands at one texel density."""

import bmesh
import bpy
import numpy
from mathutils import Vector

from ..modelling.builder import finish_shape
from ...core.errors import failed
from ...core.registry import COMMANDS
from ...core.schema import validate
from ...core.util import link_object

WEAR_ATTRIBUTE = "wear"
UNWRAP_ANGLE = 60.0


class Part:
    def __init__(self, name, data, role, wear=None, union=None, trim_top=None):
        self.trim_top = trim_top
        self.name = name
        self.data = data
        self.role = role
        self.wear = wear
        self.union = union


class Joint:
    def __init__(self, kind, host, member, cut=True):
        self.kind = kind
        self.host = host
        self.member = member
        self.cut = cut

    def report(self):
        return {"kind": self.kind, "host": self.host, "member": self.member, "cut": self.cut}


class Plan:
    def __init__(self, parts, joints, extent, notes=None, frame=None):
        self.parts = parts
        self.joints = joints
        self.extent = extent
        self.notes = notes or {}
        self.frame = frame

    def part(self, name):
        return next(part for part in self.parts if part.name == name)


def run(ctx, command, **args):
    entry = COMMANDS[command]
    return entry.run(ctx, validate(entry.schema, args))


def rest_offset(plan):
    """Moves every part so the prop's bounding box is centred on x and y and stands on z 0."""
    points = numpy.array([tuple(co) for part in plan.parts for data in [part.data] + features_of(part) for co in data.verts])
    low, high = points.min(axis=0), points.max(axis=0)
    return Vector((-(low[0] + high[0]) / 2.0, -(low[1] + high[1]) / 2.0, -low[2]))


def features_of(part):
    if part.union is None:
        return []
    return part.union if isinstance(part.union, list) else [part.union]


def framed(plan):
    """Turns a plan drawn in its design frame (a tool standing on its handle) into its rest pose (lying on its side)."""
    if plan.frame is None:
        return
    for part in plan.parts:
        part.data.transform(plan.frame)
        for data in features_of(part):
            data.transform(plan.frame)


def design_points(plan, offset, points):
    """World points of a built part back in the plan's design frame, where its wear weight is stated."""
    points = points - numpy.array(tuple(offset))
    if plan.frame is None:
        return points
    inverse = numpy.array(plan.frame.inverted().to_3x3())
    return points @ inverse.T


def shifted(plan, offset):
    for part in plan.parts:
        part.data.verts = [co + offset for co in part.data.verts]
        for data in features_of(part):
            data.verts = [co + offset for co in data.verts]
        if part.trim_top is not None:
            part.trim_top += offset.z


def object_name(prop, part):
    return f"{prop}_{part}"


def make_object(ctx, name, data, root):
    finish_shape(ctx, data, {"name": name, "location": [0.0, 0.0, 0.0], "rotation": [0.0, 0.0, 0.0], "shading": "auto", "smooth_angle": 35.0})
    obj = bpy.data.objects[name]
    if root is not None:
        obj.parent = root
    return obj


def trim(obj, z):
    """Cuts a part flush at height z and closes the cut, as a through tenon is planed flush with the seat."""
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        geometry = bm.verts[:] + bm.edges[:] + bm.faces[:]
        cut = bmesh.ops.bisect_plane(bm, geom=geometry, plane_co=(0.0, 0.0, z), plane_no=(0.0, 0.0, 1.0), clear_outer=True)
        rim = [element for element in cut["geom_cut"] if isinstance(element, bmesh.types.BMEdge)]
        bmesh.ops.holes_fill(bm, edges=rim)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(obj.data)
    finally:
        bm.free()
    obj.data.update()


def fuse(ctx, prop, part, root):
    """Joins a part's fused features (a thread on a neck, a claw on a head) into it, one closed feature at a time."""
    for index, data in enumerate(features_of(part)):
        name = f"{object_name(prop, part.name)}_feature_{index}"
        make_object(ctx, name, data, root)
        run(ctx, "boolean", name=object_name(prop, part.name), cutter=name, operation="union", solver="manifold", cutter_action="delete", manifold=True)


def cut_joints(ctx, prop, plan):
    """Cuts each joint's member out of its host, so a tenon fills its mortise and a handle its eye exactly."""
    hosts = {}
    for joint in plan.joints:
        if joint.cut:
            hosts.setdefault(joint.host, []).append(joint.member)
    for host, members in hosts.items():
        for member in sorted(set(members)):
            try:
                run(ctx, "boolean", name=object_name(prop, host), cutter=object_name(prop, member), operation="difference", solver="manifold",
                    cutter_action="keep", manifold=True, clean=False)
            except Exception as error:
                raise failed(f"cutting {member} out of {host} failed: {error}") from error
    return hosts


def wear_weights(obj, weight, to_design):
    mesh = obj.data
    values = numpy.zeros(len(mesh.vertices), dtype=numpy.float32)
    if weight is not None:
        coordinates = numpy.empty(len(mesh.vertices) * 3)
        mesh.vertices.foreach_get("co", coordinates)
        values = numpy.clip(numpy.asarray(weight(to_design(coordinates.reshape(-1, 3))), dtype=numpy.float32), 0.0, 1.0)
    attribute = mesh.attributes.get(WEAR_ATTRIBUTE) or mesh.attributes.new(WEAR_ATTRIBUTE, "FLOAT", "POINT")
    attribute.data.foreach_set("value", values)
    return float(values.max()) if len(values) else 0.0


def build(ctx, prop, plan, location):
    framed(plan)
    offset = rest_offset(plan)
    shifted(plan, offset)
    root = link_object(ctx, prop, None)
    root.empty_display_size = 0.1
    objects = {}
    for part in plan.parts:
        objects[part.name] = make_object(ctx, object_name(prop, part.name), part.data, root)
    for part in plan.parts:
        fuse(ctx, prop, part, root)
        if part.trim_top is not None:
            trim(objects[part.name], part.trim_top)
    cut_joints(ctx, prop, plan)
    worn = {part.name: wear_weights(objects[part.name], part.wear, lambda points: design_points(plan, offset, points)) for part in plan.parts}
    names = [obj.name for obj in objects.values()]
    for name in names:
        run(ctx, "uv_smart_project", name=name, angle_limit=UNWRAP_ANGLE, island_margin=0.002)
    packed = run(ctx, "uv_pack", names=names, shared=True, uniform_density=True, margin=0.004, rotate=False)
    root.location = Vector(location)
    ctx.view_layer.update()
    return {"root": root, "objects": objects, "offset": offset, "worn": worn, "uv": packed}
