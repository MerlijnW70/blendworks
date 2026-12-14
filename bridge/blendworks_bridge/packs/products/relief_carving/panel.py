import math

import bmesh
import bpy
import numpy

from ....core.errors import BridgeError, bad_args
from ...modelling.commands.clean import clean_object
from ...modelling.shading import apply_shading
from ..prop_build import run
from ..wood_build import part_report, wood_part
from ..wood_grain import frame_of, write_grain
from ..wood_joinery_shapes import flatten_needles
from .booleans import GROUND, PANEL_ATTRIBUTE, WALL, panel_kinds, panel_triangles
from .carve import carve_once
from .face import depth_problem, face_of, flat_problem, joint_problem, probe_problem
from .field import Field
from .ground import gouge_radius
from .limits import (DEFAULT_TRIANGLES, DEPTH_SOURCE, EYE_SOURCE, GOUGE_SOURCE, GROUNDING_SOURCE, MODELLING_SOURCE, PUNCH_SOURCE, SETTING_IN_SOURCE,
                     UNDERCUT, VARIATION_SOURCE)
from .rosette import levels_of

SMOOTH_ANGLE = 35.0
RIDGE_ANGLE = math.radians(14.0)
RESOLUTION = 0.0001
SLIVER = 1e-6
DETAILS = (1.0, 1.4, 2.0, 2.8, 4.0)
MERGES = (0.0,)
DEFAULT_GOUGE = {"sweep": 3, "width": 0.012}


def carve_panel(ctx, args):
    obj = wood_part(args["name"])
    frame = frame_of(obj)
    field = Field(args["field"])
    gouge = dict(DEFAULT_GOUGE, **args.get("gouge", {}))
    cap = args.get("triangles", DEFAULT_TRIANGLES)
    face, inner, rim = face_of(obj, frame, args["face"], field)
    joint_problem(obj, face, field, args["depth"])
    flat_problem(face, inner, rim)
    depth_problem(face, args["depth"])
    probe_problem(obj, face, field, args["depth"], args["draft"])
    carved = attempts(ctx, obj, face, field, args, gouge, cap)
    finish(ctx, obj)
    return report(obj, face, args, gouge, cap, carved, panel_triangles(obj.data))


def attempts(ctx, obj, face, field, args, gouge, cap):
    original = obj.data
    name = original.name
    levels = levels_of(args["depth"])
    least = None
    for detail in DETAILS:
        obj.data = original.copy()
        try:
            carved = carve_once(ctx, obj, face, field, args, gouge, levels, detail)
        except BaseException:
            discard(obj, original)
            raise
        triangles = panel_triangles(obj.data)
        if triangles <= cap:
            if original.users == 0:
                bpy.data.meshes.remove(original)
            obj.data.name = name
            return carved
        least = triangles if least is None else min(least, triangles)
        discard(obj, original)
    raise bad_args(f"the panel needs {least} triangles even at its coarsest detail, more than the cap of {cap}; raise triangles or carve a smaller field")


def discard(obj, original):
    spent = obj.data
    obj.data = original
    if spent is not original and spent.users == 0:
        bpy.data.meshes.remove(spent)


def finish(ctx, obj):
    for merge in MERGES:
        try:
            clean_object(obj, merge_distance=merge)
            break
        except BridgeError:
            continue
    flatten_needles(obj)
    mesh = obj.data
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bmesh.ops.dissolve_degenerate(bm, dist=SLIVER, edges=bm.edges)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        apply_shading(bm, "auto", SMOOTH_ANGLE)
        layer = bm.faces.layers.int.get(PANEL_ATTRIBUTE)
        for edge in bm.edges:
            if layer is not None and len(edge.link_faces) == 2 and any(face[layer] for face in edge.link_faces):
                edge.smooth = edge.calc_face_angle(0.0) <= RIDGE_ANGLE
        bm.to_mesh(mesh)
    finally:
        bm.free()
    mesh.update()
    write_grain(obj)
    run(ctx, "uv_pack", names=[obj.name], rotate=False)


def panel_points(obj, face, kinds=None):
    mesh = obj.data
    found = panel_kinds(mesh)
    chosen = found > 0 if kinds is None else numpy.isin(found, kinds)
    used = sorted({index for polygon, flag in zip(mesh.polygons, chosen) if flag for index in polygon.vertices})
    points = numpy.array([tuple(mesh.vertices[index].co) for index in used]).reshape(-1, 3)
    return face.to_face(points)


def wall_steepness(obj, face):
    mesh = obj.data
    normals = numpy.empty(len(mesh.polygons) * 3)
    mesh.polygons.foreach_get("normal", normals)
    areas = numpy.empty(len(mesh.polygons))
    mesh.polygons.foreach_get("area", areas)
    normals = normals.reshape(-1, 3)[(panel_kinds(mesh) == WALL) & (areas >= RESOLUTION * RESOLUTION)] @ face.axes
    return numpy.degrees(numpy.arccos(numpy.clip(numpy.abs(normals[:, 2]), 0.0, 1.0)))


def report(obj, face, args, gouge, cap, carved, triangles):
    heights = panel_points(obj, face)[:, 2]
    ground = panel_points(obj, face, [GROUND])[:, 2] + args["depth"]
    walls = wall_steepness(obj, face)
    sources = {"setting_in": SETTING_IN_SOURCE, "grounding": PUNCH_SOURCE if args["ground"] == "punched" else GROUNDING_SOURCE, "gouge": GOUGE_SOURCE,
               "modelling": MODELLING_SOURCE, "variation": VARIATION_SOURCE, "depth": DEPTH_SOURCE}
    if carved["eyes"]:
        sources["eyes"] = EYE_SOURCE
    result = part_report(obj)
    result["relief"] = {
        "motif": args["motif"], "face": face.name, "scale": round(carved["scale"], 4), "depth": args["depth"], "draft": args["draft"], "ground": args["ground"],
        "deepest": round(float(-heights.min()), 6), "highest": round(float(heights.max()), 6),
        "ground_off": round(float(numpy.abs(ground).max()), 6) if len(ground) else 0.0, "least_wall_angle": round(float(walls.min()), 2) if len(walls) else None, "triangles": triangles, "triangle_cap": cap,
        "gouge": {"sweep": gouge["sweep"], "width": gouge["width"], "radius": round(gouge_radius(gouge), 5)}, "elements": carved["elements"],
        "eyes": carved["eyes"], "thickness_under": round(face.thickness, 4), "undercut": UNDERCUT, "source": sources,
    }
    return result
