import functools
import json

import bmesh
import bpy
import numpy

from ...core.errors import bad_args
from ...core.topology import manifold_report
from ...core.util import link_object
from .glass_body import SEGMENTS, body_geometry, inclusion_geometry
from .glass_cut_mesh import applied_cuts, fused_applications, is_closed
from .glass_surfaces import applied_surfaces
from .glass_wall import ClosedBore
from .glass_optics import body_absorption, seen_colour
from .glass_shader import air_material, glass_material, lattimo_material, layer_absorption, layer_material

PIECE_KEY = "_glass_piece"
EARLIER_PIECE_KEY = "glass_piece"
THICKNESS = "glass_thickness"
COMPANIONS = ("canes", "seeds")


def load(obj):
    text = obj.get(PIECE_KEY) or obj.get(EARLIER_PIECE_KEY)
    if not text:
        raise bad_args(f"{obj.name} is not a glass piece; start one with glass_gather")
    return json.loads(text)


def store(obj, piece):
    obj[PIECE_KEY] = json.dumps(piece, separators=(",", ":"))
    if EARLIER_PIECE_KEY in obj:
        del obj[EARLIER_PIECE_KEY]


def piece_object(name):
    obj = bpy.data.objects.get(name)
    if obj is None or obj.type != "MESH" or (PIECE_KEY not in obj and EARLIER_PIECE_KEY not in obj):
        raise bad_args(f"no glass piece {name}; start one with glass_gather")
    return obj


def filled_mesh(mesh, verts, faces, uvs=None, smooth=True, flipped_from=None, oriented=False):
    mesh.clear_geometry()
    mesh.from_pydata([tuple(map(float, co)) for co in verts], [], [tuple(face) for face in faces])
    mesh.validate(verbose=False)
    if uvs is not None and len(mesh.polygons) == len(uvs):
        layer = mesh.uv_layers.new(name="UVMap")
        layer.uv.foreach_set("vector", numpy.array([value for face in uvs for corner in face for value in corner], dtype=numpy.float32))
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        closed = manifold_report(bm)["manifold"]
        if closed and not oriented:
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        if closed:
            if flipped_from is not None and flipped_from < len(bm.faces):
                bm.faces.ensure_lookup_table()
                bmesh.ops.reverse_faces(bm, faces=[bm.faces[index] for index in range(flipped_from, len(bm.faces))])
        for face in bm.faces:
            face.smooth = smooth
        bm.to_mesh(mesh)
    finally:
        bm.free()
    mesh.update()
    return closed


def object_with_mesh(ctx, name, parent=None):
    obj = bpy.data.objects.get(name)
    if obj is None:
        obj = link_object(ctx, name, bpy.data.meshes.new(name))
    if parent is not None:
        obj.parent = parent
    return obj


def write_thickness(mesh, values):
    attribute = mesh.attributes.get(THICKNESS) or mesh.attributes.new(THICKNESS, "FLOAT", "POINT")
    attribute.data.foreach_set("value", numpy.asarray(values, dtype=numpy.float32))


def materials_for(piece):
    glass = piece["glass"]
    body = glass_material(f"glass_{glass}" + ("" if not piece.get("oxides") else "_" + "_".join(sorted(piece["oxides"]))), glass, piece.get("oxides"))
    return body, lattimo_material(), air_material(glass)


def refusing_closed_bores(run):
    @functools.wraps(run)
    def checked(ctx, args):
        try:
            return run(ctx, args)
        except ClosedBore as error:
            raise bad_args(str(error)) from error

    return checked


def assign(obj, material):
    obj.data.materials.clear()
    obj.data.materials.append(material)


def rebuild(ctx, name, piece, segments=SEGMENTS):
    obj = object_with_mesh(ctx, name)
    store(obj, piece)
    verts, faces, uvs, thickness, flipped_from = body_geometry(piece, segments)
    closed = filled_mesh(obj.data, verts, faces, uvs, flipped_from=flipped_from, oriented=True)
    write_thickness(obj.data, thickness)
    x, y, z = piece.get("location", [0.0, 0.0, 0.0])
    obj.location = (x, y, z - float(numpy.asarray(verts)[:, 2].min()))
    body, lattimo, air = materials_for(piece)
    assign(obj, body)
    applied_report = fused_applications(ctx, obj, piece)
    cut_report = applied_cuts(ctx, obj, piece)
    if cut_report is not None or applied_report is not None:
        closed = is_closed(obj.data)
    surface_report = applied_surfaces(obj, piece)
    inclusions = inclusion_geometry(piece, segments)
    report = {"name": obj.name, "closed": closed, "vertices": len(obj.data.vertices), "thickness": thickness_report(thickness)}
    if cut_report is not None:
        report["cuts"] = cut_report
    report["surface"] = surface_report
    if applied_report is not None:
        report["applied"] = applied_report
    report["colour"] = seen_colour(body_absorption(piece["glass"], piece.get("oxides")))
    if piece.get("layers"):
        report["layer_colours"] = [seen_colour(layer_absorption(piece["glass"], layer)) for layer in piece["layers"]]
    wing_material = body
    for wing in piece.get("wings", []):
        if wing.get("oxide"):
            wing_material = glass_material(f"glass_{piece['glass']}_{wing['oxide']}", piece["glass"], {wing["oxide"]: wing["share"]})
    companions = [("canes", lattimo, inclusions["canes"]), ("seeds", air, inclusions["seeds"]), ("wings", wing_material, inclusions["wings"])]
    for index, (layer, shell) in enumerate(zip(piece.get("layers", []), inclusions["layers"])):
        companions.append((f"layer{index}", layer_material(piece["glass"], layer), shell))
    for kind, material, (verts_k, faces_k) in companions:
        companion = companion_mesh(ctx, obj, f"{name}_{kind}", verts_k, faces_k, material, kind.startswith("layer"))
        if companion is not None:
            report[kind] = {"name": companion.name, "vertices": len(verts_k)}
    return obj, report


def companion_mesh(ctx, parent, companion_name, verts, faces, material, oriented=False):
    if not len(faces):
        existing = bpy.data.objects.get(companion_name)
        if existing is not None:
            bpy.data.objects.remove(existing, do_unlink=True)
        return None
    companion = object_with_mesh(ctx, companion_name, parent)
    filled_mesh(companion.data, verts, faces, oriented=oriented)
    assign(companion, material)
    return companion


def thickness_report(values):
    values = numpy.asarray(values)
    positive = values[values > 0.0]
    if not len(positive):
        return None
    return {"min": round(float(positive.min()), 5), "median": round(float(numpy.median(positive)), 5), "max": round(float(positive.max()), 5)}
