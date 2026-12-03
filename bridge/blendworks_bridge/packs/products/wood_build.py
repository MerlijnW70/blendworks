import bmesh
import bpy
import numpy
from mathutils import Matrix, Vector

from ...core.errors import bad_args
from ...core.topology import manifold_report
from ..materials.timber_scans import scan_for
from ..materials.timber_species import species
from ..materials.uvlayout import pack_islands
from ..modelling.shading import apply_shading
from .prop_build import make_object, run
from .wood_bark import sync_bark
from .wood_grain import FRAME_PROPERTY, frame_of, grain_report, store_frame, write_grain

SMOOTH_ANGLE = 35.0


SCAN_NOTE = "timber_scan"


def timber_material(ctx, species_name, finish, figure, stain="none"):
    name = f"timber_{species_name}_{finish}" + ("" if stain == "none" else f"_{stain}")
    material = bpy.data.materials.get(name)
    if material is None or material.get(SCAN_NOTE) != scan_wanted(ctx, species_name):
        result = run(ctx, "material_procedural", name=name, timber={"species": species_name, "finish": finish, "figure": figure, "stain": stain})
        material = bpy.data.materials[name]
        material[SCAN_NOTE] = result.get("scan", "procedural")
    return material, material[SCAN_NOTE]


def scan_wanted(ctx, species_name):
    root = getattr(getattr(ctx, "workspace", None), "root", None)
    return scan_for(root, species_name)[1]


def wood_part(name):
    obj = bpy.data.objects.get(name)
    if obj is None or obj.type != "MESH":
        raise bad_args(f"no mesh object {name}")
    try:
        frame_of(obj)
    except ValueError as error:
        raise bad_args(str(error)) from error
    return obj


def wood_parts(names):
    found = []
    for name in names:
        obj = bpy.data.objects.get(name)
        children = [child for child in obj.children_recursive if child.type == "MESH" and child.get(FRAME_PROPERTY)] if obj is not None else []
        if obj is not None and obj.type != "MESH" and children:
            found.extend(child for child in children if child not in found)
        elif wood_part(name) not in found:
            found.append(wood_part(name))
    return found


def data_centre(data):
    points = numpy.array([tuple(point) for point in data.verts], dtype=float).reshape(-1, 3)
    return Vector(tuple((points.min(axis=0) + points.max(axis=0)) / 2.0)) if len(points) else Vector((0.0, 0.0, 0.0))


def new_part(ctx, name, data, frame):
    centre = data_centre(data)
    data.transform(Matrix.Translation(-centre))
    frame["path"] = [list(map(float, Vector(point) - centre)) for point in frame["path"]]
    obj = make_object(ctx, name, data, None)
    obj.matrix_world = Matrix.Translation(centre)
    store_frame(obj, frame)
    write_grain(obj)
    sync_bark(obj, data, frame)
    return obj


def set_mesh(obj, data):
    pack_islands(data)
    mesh = bpy.data.meshes.new(obj.data.name)
    data.to_mesh(mesh)
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        if manifold_report(bm)["manifold"]:
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        for edge in bm.edges:
            edge.smooth = True
        apply_shading(bm, "auto", SMOOTH_ANGLE)
        bm.normal_update()
        bm.to_mesh(mesh)
    finally:
        bm.free()
    for material in obj.data.materials:
        mesh.materials.append(material)
    old = obj.data
    obj.data = mesh
    if old.users == 0:
        bpy.data.meshes.remove(old)
    write_grain(obj)
    sync_bark(obj, data, frame_of(obj))
    return obj


def centre_origin(obj):
    points = numpy.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", points)
    points = points.reshape(-1, 3)
    centre = (points.min(axis=0) + points.max(axis=0)) / 2.0
    obj.data.transform(Matrix.Translation(Vector(-centre)))
    obj.matrix_world = obj.matrix_world @ Matrix.Translation(Vector(centre))
    frame = frame_of(obj)
    frame["path"] = [list(map(float, numpy.asarray(point) - centre)) for point in frame["path"]]
    store_frame(obj, frame)
    write_grain(obj)
    return obj


def mesh_volume(obj):
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        closed = manifold_report(bm)["manifold"]
        return abs(bm.calc_volume(signed=True)) if closed else None, closed
    finally:
        bm.free()


def world_extent(obj):
    points = numpy.array([obj.matrix_world @ vertex.co for vertex in obj.data.vertices])
    low, high = points.min(axis=0), points.max(axis=0)
    return [round(float(value), 4) for value in low], [round(float(value), 4) for value in high]


def part_report(obj):
    volume, closed = mesh_volume(obj)
    frame = frame_of(obj)
    low, high = world_extent(obj)
    triangles = sum(len(polygon.vertices) - 2 for polygon in obj.data.polygons)
    return {
        "name": obj.name,
        "grain": grain_report(obj),
        "bounds": {"min": low, "max": high},
        "closed": closed,
        "volume": round(volume, 8) if volume is not None else None,
        "mass": round(volume * species(frame["species"]).density, 4) if volume is not None else None,
        "triangles": triangles,
    }
